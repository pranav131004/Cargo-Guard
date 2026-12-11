"""
POST /sensors/device-readings with the ACTUAL Arduino/ESP32 payload
(raw MPU6050, gps_valid, UNKNOWN door) and container lookup via the device.
The older payload tests stay in test_device_readings.py.
"""
import math
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.models.models import Container, DigitalTwinState, IoTDevice, SensorReading
from tests.test_device_readings import KEY, _client, _post, _world

G = 9.80665

# What the Arduino sends (ESP32 adds device_id), sensor at rest, no GPS fix
ARDUINO = {
    "device_id": "ESP32-01",
    "temperature": 28.30,
    "humidity": 63.20,
    "ax": 0.0, "ay": 0.0, "az": G,
    "gx": -1.962, "gy": 0.5, "gz": 0.1,
    "door_status": "CLOSED",
    "gps_valid": False,
    "latitude": None,
    "longitude": None,
}


@pytest.fixture(autouse=True)
def device_settings(monkeypatch):
    monkeypatch.setattr(settings, "device_api_key", KEY)
    monkeypatch.setattr(settings, "sensor_imu_rest_vector", "0,0,1")
    monkeypatch.setattr(settings, "sensor_imu_static_tolerance_ms2", 1.5)
    monkeypatch.setattr(settings, "sensor_imu_min_magnitude_ms2", 2.0)
    monkeypatch.setattr(settings, "sensor_events_auto_process", False)


def _saved(db):
    [reading] = [o for o in db.added if isinstance(o, SensorReading)]
    return reading


def test_actual_arduino_payload_is_accepted_and_raw_values_stored():
    db, container, shipment_id = _world()
    r = _post(_client(db), ARDUINO)
    assert r.status_code == 201, r.text
    body = r.json()

    reading = _saved(db)
    assert reading.shipment_id == shipment_id
    assert reading.container_id == container.id
    assert (reading.accel_x, reading.accel_y, reading.accel_z) == (0.0, 0.0, G)
    assert (reading.gyro_x, reading.gyro_y, reading.gyro_z) == (-1.962, 0.5, 0.1)
    assert reading.gps_valid is False
    assert reading.latitude is None and reading.longitude is None
    assert reading.temperature_c == 28.30 and reading.door_open is False
    # calculated by the backend
    assert reading.vibration_level == pytest.approx(0.0)
    assert reading.tilt == pytest.approx(0.0)
    # returned to the device
    assert body["reading"]["accel_z"] == pytest.approx(G)
    assert body["reading"]["gyro_x"] == pytest.approx(-1.962)
    assert body["reading"]["gps_valid"] is False
    assert body["missing_fields"] == ["latitude", "longitude"]  # no GPS fix
    assert body["reading"]["data_quality"] == "partial"


def test_container_comes_from_the_registered_device_when_not_sent():
    db, container, shipment_id = _world()
    r = _post(_client(db), ARDUINO)  # no container_id
    assert r.status_code == 201, r.text
    assert r.json()["container_number"] == "CONT-001"
    assert _saved(db).container_id == container.id


def test_device_without_container_link_and_no_container_id_is_409():
    db, _, _ = _world()
    db.results[IoTDevice].container_id = None
    r = _post(_client(db), ARDUINO)
    assert r.status_code == 409
    assert "not linked to a container" in r.json()["detail"]
    assert not db.committed


def test_device_container_missing_is_404():
    db, _, _ = _world()
    db.results[Container] = None
    r = _post(_client(db), ARDUINO)
    assert r.status_code == 404


def test_unregistered_device_is_rejected():
    db, _, _ = _world(device=False)
    r = _post(_client(db), ARDUINO)
    assert r.status_code == 404
    assert not db.committed


def test_no_container_and_no_device_is_422():
    db, _, _ = _world()
    body = {k: v for k, v in ARDUINO.items() if k != "device_id"}
    r = _post(_client(db), body)
    assert r.status_code == 422


def test_container_without_active_shipment_is_409():
    db, _, _ = _world(assignment=False)
    r = _post(_client(db), ARDUINO)
    assert r.status_code == 409
    assert not db.committed


def test_wrong_device_key_is_401_for_new_payload():
    db, _, _ = _world()
    assert _post(_client(db), ARDUINO, key="wrong").status_code == 401
    assert _post(_client(db), ARDUINO, key=None).status_code == 401
    assert not db.committed


@pytest.mark.parametrize("change", [
    {"ax": 500.0},                 # beyond any MPU6050 range
    {"gz": 99999.0},
    {"door_status": "AJAR"},
    {"humidity": 120},
    {"gps_valid": "maybe"},
    {"temperature": "hot"},
])
def test_invalid_values_are_422(change):
    db, _, _ = _world()
    r = _post(_client(db), {**ARDUINO, **change})
    assert r.status_code == 422
    assert not db.committed


def test_malformed_json_is_422():
    db, _, _ = _world()
    r = _client(db).post("/sensors/device-readings",
                         content=b'{"device_id": "ESP32-01", "temperature": 28.3',
                         headers={"X-Device-Key": KEY, "Content-Type": "application/json"})
    assert r.status_code == 422
    assert not db.committed


def test_nan_and_infinity_are_rejected():
    db, _, _ = _world()
    for bad in (b"NaN", b"Infinity"):
        r = _client(db).post(
            "/sensors/device-readings",
            content=b'{"device_id": "ESP32-01", "temperature": ' + bad + b"}",
            headers={"X-Device-Key": KEY, "Content-Type": "application/json"})
        assert r.status_code == 422
    assert not db.committed


def test_unknown_door_is_stored_as_not_known():
    db, _, _ = _world()
    r = _post(_client(db), {**ARDUINO, "door_status": "UNKNOWN"})
    assert r.status_code == 201
    assert _saved(db).door_open is None
    assert "door_status" in r.json()["missing_fields"]


def test_reading_with_only_gps_flag_has_no_sensor_values():
    db, _, _ = _world()
    r = _post(_client(db), {"device_id": "ESP32-01", "gps_valid": False})
    assert r.status_code == 422


def test_invalid_gps_keeps_the_last_valid_container_position():
    db, container, _ = _world()
    container.current_latitude, container.current_longitude = 19.07, 72.87
    r = _post(_client(db), {**ARDUINO, "gps_valid": False, "latitude": 1.0, "longitude": 2.0})
    assert r.status_code == 201
    assert (container.current_latitude, container.current_longitude) == (19.07, 72.87)
    assert _saved(db).latitude is None
    assert any("no fix" in n for n in r.json()["notes"])


def test_zero_zero_position_is_ignored():
    db, container, _ = _world()
    container.current_latitude, container.current_longitude = 19.07, 72.87
    r = _post(_client(db), {**ARDUINO, "gps_valid": True, "latitude": 0.0, "longitude": 0.0})
    assert r.status_code == 201
    assert (container.current_latitude, container.current_longitude) == (19.07, 72.87)
    assert _saved(db).gps_valid is False


def test_valid_gps_fix_updates_the_container_position():
    db, container, _ = _world()
    r = _post(_client(db), {**ARDUINO, "gps_valid": True, "latitude": 18.95, "longitude": 72.83})
    assert r.status_code == 201
    assert (container.current_latitude, container.current_longitude) == (18.95, 72.83)
    assert _saved(db).gps_valid is True
    assert r.json()["missing_fields"] == []


def test_moving_sensor_vibration_stored_tilt_left_empty_with_note():
    db, _, _ = _world()
    r = _post(_client(db), {**ARDUINO, "ax": 17.293, "ay": -7.204, "az": -10.910})
    assert r.status_code == 201
    reading = _saved(db)
    expected = math.sqrt(17.293**2 + 7.204**2 + 10.910**2) - G
    assert reading.vibration_level == pytest.approx(expected, abs=1e-3)
    assert reading.tilt is None
    assert "tilt" in r.json()["missing_fields"]
    assert any("tilt not calculated" in n for n in r.json()["notes"])


def test_digital_twin_and_device_are_updated():
    twin = SimpleNamespace(shipment_id=None, last_updated_at=None, physical_status="unknown")
    db, _, shipment_id = _world(twin=twin)
    r = _post(_client(db), {**ARDUINO, "door_status": "OPEN"})
    assert r.status_code == 201
    assert twin.shipment_id == shipment_id
    assert twin.physical_status == "door_open"
    device = db.results[IoTDevice]
    assert device.connection_status == "online" and device.last_seen_at is not None


def test_missing_twin_is_created():
    db, container, shipment_id = _world(twin=None)
    assert _post(_client(db), ARDUINO).status_code == 201
    [twin] = [o for o in db.added if isinstance(o, DigitalTwinState)]
    assert twin.container_id == container.id and twin.shipment_id == shipment_id
    assert twin.physical_status == "door_closed"
