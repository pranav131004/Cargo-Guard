"""
End to end on a REAL SQLAlchemy session (in-memory SQLite):
ESP32 payload -> POST /sensors/device-readings -> stored reading, events ->
GET /containers/{id}/digital-twin.

Covers device / container / shipment association, raw MPU6050 storage,
GPS last-valid-position, ONLINE / STALE / OFFLINE, sensor data status,
event generation (incl. "one bump is not an event") and the shared
ingestion path used by the officer endpoint.
SQLite has no JSONB, so JSONB columns are created as JSON for tests only.
"""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import Base, get_db
from app.models.models import (
    Container,
    ContainerShipment,
    DigitalTwinState,
    IoTDevice,
    SensorEvent,
    SensorReading,
    Shipment,
)
from app.routers import containers, sensors

KEY = "twin-test-key"
G = 9.80665
EXISTING_TWIN_FIELDS = {
    "id", "container_id", "container_number", "monitoring_mode", "shipment_id",
    "physical_status", "cargo_layout", "inspection_status", "latest_scan_id",
    "risk_level", "last_updated_at",
}


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kw):  # test-only: SQLite has no JSONB
    return "JSON"


@pytest.fixture
def env(monkeypatch):
    for name, value in {
        "device_api_key": KEY,
        "sensor_events_auto_process": True,
        "sensor_imu_rest_vector": "0,0,1",
        "sensor_imu_static_tolerance_ms2": 1.5,
        "sensor_imu_min_magnitude_ms2": 2.0,
        "sensor_imu_min_consecutive": 3,
        "sensor_vibration_max": 2.0,
        "sensor_tilt_max": 15.0,
        "sensor_data_gap_minutes": 30.0,
        "device_online_seconds": 60,
        "device_offline_seconds": 300,
        "digital_twin_recent_events": 10,
    }.items():
        monkeypatch.setattr(settings, name, value)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    db = Session()

    ship = Shipment(id=uuid.uuid4(), shipment_ref="SHP-IOT-1")
    cont = Container(id=uuid.uuid4(), container_number="CONT-001", monitoring_mode="real")
    db.add_all([
        ship, cont,
        ContainerShipment(id=uuid.uuid4(), container_id=cont.id, shipment_id=ship.id,
                          assignment_status="active"),
        IoTDevice(id=uuid.uuid4(), device_id="ESP32-01", container_id=cont.id),
        DigitalTwinState(id=uuid.uuid4(), container_id=cont.id, cargo_layout={}),
    ])
    db.commit()

    app = FastAPI()
    app.include_router(sensors.router)
    app.include_router(containers.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=None)
    client = TestClient(app)
    t0 = datetime.now(timezone.utc) - timedelta(minutes=10)

    def post(recorded_at=None, **values):
        body = {"device_id": "ESP32-01", "temperature": 28.3, "humidity": 63.2,
                "ax": 0.0, "ay": 0.0, "az": G, "gx": 0.1, "gy": 0.0, "gz": 0.0,
                "door_status": "CLOSED", "gps_valid": False,
                "latitude": None, "longitude": None, **values}
        if recorded_at is not None:
            body["recorded_at"] = recorded_at.isoformat()
        r = client.post("/sensors/device-readings", json=body, headers={"X-Device-Key": KEY})
        assert r.status_code == 201, r.text
        return r.json()

    def twin():
        r = client.get(f"/containers/{cont.id}/digital-twin")
        assert r.status_code == 200, r.text
        return r.json()

    yield SimpleNamespace(db=db, ship=ship, cont=cont, client=client, post=post,
                          twin=twin, t0=t0, Session=Session)
    db.close()
    engine.dispose()


def _device(env):
    return env.db.query(IoTDevice).filter(IoTDevice.device_id == "ESP32-01").one()


# --- association + raw storage -------------------------------------------------

def test_reading_is_linked_to_device_container_and_active_shipment(env):
    out = env.post()
    with env.Session() as s:  # read back with a separate session
        [row] = s.query(SensorReading).all()
        assert row.shipment_id == env.ship.id
        assert row.container_id == env.cont.id
        assert row.iot_device_id == _device(env).id
        assert row.device_id == "ESP32-01"
        assert float(row.accel_z) == pytest.approx(G) and float(row.gyro_x) == pytest.approx(0.1)
        assert row.gps_valid is False
        assert float(row.vibration_level) == pytest.approx(0.0)
        assert float(row.tilt) == pytest.approx(0.0)
    assert out["container_number"] == "CONT-001"


# --- Digital Twin response --------------------------------------------------------

def test_digital_twin_keeps_existing_fields_and_adds_live_view(env):
    env.post(door_status="CLOSED")
    t = env.twin()

    assert EXISTING_TWIN_FIELDS <= set(t)                     # nothing removed
    assert t["container_id"] == str(env.cont.id)
    assert t["shipment_id"] == str(env.ship.id)
    assert t["physical_status"] == "door_closed"

    assert t["active_shipment"]["shipment_ref"] == "SHP-IOT-1"
    assert t["device_status"] == "ONLINE"
    assert t["devices"][0]["device_id"] == "ESP32-01"
    assert t["temperature_c"] == pytest.approx(28.3)
    assert t["humidity_percent"] == pytest.approx(63.2)
    assert t["door_status"] == "CLOSED"
    assert t["accelerometer"] == {"x": 0.0, "y": 0.0, "z": pytest.approx(G), "unit": "m/s^2"}
    assert t["gyroscope"]["x"] == pytest.approx(0.1) and t["gyroscope"]["unit"] == "deg/s"
    assert t["vibration_level"] == pytest.approx(0.0)
    assert t["tilt"] == pytest.approx(0.0)
    assert t["gps_valid"] is False
    assert t["last_known_location"] is None                    # never had a fix
    assert t["last_sensor_update"] is not None
    assert t["sensor_data_status"] == "AVAILABLE"
    assert "gps_position" in t["latest_reading"]["missing_sensors"]
    assert t["recent_events"] == []


def test_last_valid_gps_position_is_kept_when_fix_is_lost(env):
    env.post(recorded_at=env.t0, gps_valid=True, latitude=18.95, longitude=72.83)
    env.post(recorded_at=env.t0 + timedelta(seconds=5), gps_valid=False)
    env.post(recorded_at=env.t0 + timedelta(seconds=10), gps_valid=True, latitude=0.0, longitude=0.0)
    t = env.twin()
    assert t["gps_valid"] is False                             # latest reading: no fix
    loc = t["last_known_location"]
    assert (loc["latitude"], loc["longitude"]) == (pytest.approx(18.95), pytest.approx(72.83))
    assert loc["recorded_at"].startswith((env.t0.replace(tzinfo=None)).isoformat()[:19])


# --- device status / data status -------------------------------------------------

@pytest.mark.parametrize("seconds_ago,expected", [(30, "ONLINE"), (120, "STALE"), (1000, "OFFLINE")])
def test_device_status_from_last_seen(env, seconds_ago, expected):
    device = _device(env)
    device.last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
    env.db.commit()
    t = env.twin()
    assert t["device_status"] == expected
    assert t["devices"][0]["status"] == expected


def test_device_never_seen_is_offline_and_no_data_is_reported(env):
    t = env.twin()
    assert t["device_status"] == "OFFLINE"
    assert t["sensor_data_status"] == "NO_DATA"
    assert t["latest_reading"] is None
    assert t["temperature_c"] is None and t["door_status"] == "UNKNOWN"


def test_container_without_device_reports_no_device(env):
    env.db.delete(_device(env))
    env.db.commit()
    t = env.twin()
    assert t["device_status"] == "NO_DEVICE"
    assert t["sensor_data_status"] == "NO_DEVICE"


@pytest.mark.parametrize("seconds_ago,expected", [(120, "STALE"), (3600, "UNAVAILABLE")])
def test_old_latest_reading_is_not_shown_as_current(env, seconds_ago, expected):
    env.post(recorded_at=datetime.now(timezone.utc) - timedelta(seconds=seconds_ago))
    t = env.twin()
    assert t["sensor_data_status"] == expected
    assert "old" in t["sensor_data_message"] or "last values" in t["sensor_data_message"]


def test_digital_twin_still_404_without_twin_row(env):
    env.db.query(DigitalTwinState).delete()
    env.db.commit()
    assert env.client.get(f"/containers/{env.cont.id}/digital-twin").status_code == 404


# --- events --------------------------------------------------------------------

def _events(env, event_type):
    with env.Session() as s:
        return s.query(SensorEvent).filter(SensorEvent.event_type == event_type).all()


def test_one_or_two_bumps_are_not_a_vibration_event(env):
    bump = {"ax": 0.0, "ay": 0.0, "az": G + 4.0}       # 4 m/s^2 over 1 g
    env.post(recorded_at=env.t0)
    env.post(recorded_at=env.t0 + timedelta(seconds=1), **bump)
    env.post(recorded_at=env.t0 + timedelta(seconds=2), **bump)
    env.post(recorded_at=env.t0 + timedelta(seconds=3))
    assert _events(env, "HIGH_VIBRATION") == []


def test_sustained_vibration_becomes_one_review_event(env):
    bump = {"ax": 0.0, "ay": 0.0, "az": G + 4.0}
    for i in range(4):
        env.post(recorded_at=env.t0 + timedelta(seconds=i), **bump)
    [event] = _events(env, "HIGH_VIBRATION")
    assert event.severity == "REVIEW"                    # evidence, not "cargo damaged"
    assert float(event.peak_value) == pytest.approx(4.0, abs=1e-3)
    assert len(event.reading_ids) == 4
    assert event.readings[0]["accel_z"] == pytest.approx(G + 4.0)
    t = env.twin()
    assert [e["event_type"] for e in t["recent_events"]] == ["HIGH_VIBRATION"]
    assert t["recent_events"][0]["review_status"] == "UNREVIEWED"


def test_sustained_tilt_becomes_an_event(env):
    tipped = {"ax": 4.903, "ay": 0.0, "az": 8.493}       # 30 deg, at rest
    for i in range(3):
        env.post(recorded_at=env.t0 + timedelta(seconds=i), **tipped)
    [event] = _events(env, "HIGH_TILT")
    assert float(event.peak_value) == pytest.approx(30.0, abs=0.05)


def test_door_opening_creates_the_existing_alert_event(env):
    env.post(recorded_at=env.t0, door_status="CLOSED")
    env.post(recorded_at=env.t0 + timedelta(seconds=5), door_status="OPEN")
    [event] = _events(env, "DOOR_OPEN")
    assert event.severity == "ALERT"
    assert env.twin()["physical_status"] == "door_open"


def test_older_ready_made_vibration_keeps_the_one_reading_rule(env):
    r = env.client.post("/sensors/device-readings", headers={"X-Device-Key": KEY}, json={
        "container_id": "CONT-001", "device_id": "ESP32-01", "temperature": 25,
        "door_status": "CLOSED", "vibration": 5.0, "tilt": 2.0,
        "recorded_at": env.t0.isoformat()})
    assert r.status_code == 201, r.text
    assert len(_events(env, "HIGH_VIBRATION")) == 1


# --- officer endpoint uses the same ingestion rules ------------------------------

def test_officer_endpoint_shares_gps_rules_and_twin_update(env):
    env.cont.current_latitude, env.cont.current_longitude = 19.07, 72.87
    env.db.commit()
    r = env.client.post("/sensors/readings", json={
        "shipment_id": str(env.ship.id), "container_id": str(env.cont.id),
        "temperature_c": 26.0, "door_open": True, "latitude": 0.0, "longitude": 0.0})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["latitude"] is None and body["gps_valid"] is False   # 0,0 ignored
    env.db.refresh(env.cont)
    assert (float(env.cont.current_latitude), float(env.cont.current_longitude)) == (19.07, 72.87)
    assert env.twin()["physical_status"] == "door_open"

    r = env.client.post("/sensors/readings", json={
        "shipment_id": str(env.ship.id), "container_id": str(env.cont.id),
        "latitude": 18.9, "longitude": 72.8})
    assert r.status_code == 201
    env.db.refresh(env.cont)
    assert float(env.cont.current_latitude) == pytest.approx(18.9)
