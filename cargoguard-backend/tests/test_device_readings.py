"""Tests for POST /sensors/device-readings (ESP32, device key auth)."""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.database import get_db
from app.models.models import (
    Container,
    ContainerShipment,
    DigitalTwinState,
    IoTDevice,
    SensorReading,
)
from app.routers import sensors

KEY = "test-device-key"


class _Query:
    def __init__(self, result):
        self.result = result

    def filter(self, *a, **k):
        return self

    def order_by(self, *a, **k):
        return self

    def first(self):
        return self.result


class FakeDB:
    def __init__(self, results):
        self.results = results
        self.added = []
        self.committed = False

    def query(self, model):
        return _Query(self.results.get(model))

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def refresh(self, obj):
        if isinstance(obj, SensorReading):
            obj.id = obj.id or uuid.uuid4()
            obj.created_at = datetime.now(timezone.utc)


def _world(device_container=None, assignment=True, device=True, twin=None):
    container = SimpleNamespace(
        id=uuid.uuid4(), container_number="CONT-001",
        current_latitude=None, current_longitude=None, updated_at=None,
    )
    shipment_id = uuid.uuid4()
    results = {
        Container: container,
        ContainerShipment: SimpleNamespace(shipment_id=shipment_id) if assignment else None,
        IoTDevice: SimpleNamespace(
            id=uuid.uuid4(), device_id="ESP32-01",
            container_id=device_container or container.id,
            connection_status="offline", last_seen_at=None,
        ) if device else None,
        DigitalTwinState: twin,
    }
    return FakeDB(results), container, shipment_id


@pytest.fixture(autouse=True)
def device_key(monkeypatch):
    monkeypatch.setattr(settings, "device_api_key", KEY)


def _client(db):
    app = FastAPI()
    app.include_router(sensors.router)
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app)


FULL = {
    "container_id": "CONT-001",
    "device_id": "ESP32-01",
    "temperature": 24.5,
    "humidity": 61,
    "latitude": 19.07,
    "longitude": 72.87,
    "door_status": "CLOSED",
    "vibration": 0.2,
    "tilt": 3.5,
}


def _post(client, body, key=KEY):
    headers = {"X-Device-Key": key} if key is not None else {}
    return client.post("/sensors/device-readings", json=body, headers=headers)


def test_full_esp32_reading_is_mapped_and_saved():
    db, container, shipment_id = _world()
    r = _post(_client(db), FULL)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["container_number"] == "CONT-001"
    assert body["missing_fields"] == []
    reading = body["reading"]
    assert reading["temperature_c"] == 24.5
    assert reading["humidity_percent"] == 61
    assert reading["door_open"] is False
    assert reading["vibration_level"] == 0.2
    assert reading["tilt"] == 3.5
    assert reading["shipment_id"] == str(shipment_id)
    assert reading["data_source"] == "real"
    assert reading["data_quality"] == "complete"
    assert container.current_latitude == 19.07
    assert db.committed
    twin = next(o for o in db.added if isinstance(o, DigitalTwinState))
    assert twin.physical_status == "door_closed"
    assert db.results[IoTDevice].connection_status == "online"


def test_missing_values_are_accepted_as_partial():
    db, container, _ = _world()
    r = _post(_client(db), {"container_id": "CONT-001", "temperature": 30, "door_status": "open"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["reading"]["data_quality"] == "partial"
    assert body["reading"]["door_open"] is True
    assert body["reading"]["humidity_percent"] is None
    assert set(body["missing_fields"]) == {"humidity", "latitude", "longitude", "vibration", "tilt"}
    assert container.current_latitude is None  # position untouched without GPS


def test_tilt_switch_boolean_is_stored_as_number():
    db, _, _ = _world()
    r = _post(_client(db), {"container_id": "CONT-001", "tilt": True})
    assert r.status_code == 201, r.text
    assert r.json()["reading"]["tilt"] == 1.0


def test_reading_with_no_values_is_rejected():
    db, _, _ = _world()
    r = _post(_client(db), {"container_id": "CONT-001"})
    assert r.status_code == 422
    assert not db.committed


@pytest.mark.parametrize("key", [None, "wrong-key"])
def test_wrong_or_missing_key_is_401(key):
    db, _, _ = _world()
    r = _post(_client(db), FULL, key=key)
    assert r.status_code == 401
    assert not db.added


def test_no_key_configured_is_503(monkeypatch):
    monkeypatch.setattr(settings, "device_api_key", "")
    db, _, _ = _world()
    assert _post(_client(db), FULL).status_code == 503


def test_officer_login_not_needed():
    # No Authorization header at all, only the device key
    db, _, _ = _world()
    assert _post(_client(db), FULL).status_code == 201


def test_bad_door_status_is_422():
    db, _, _ = _world()
    r = _post(_client(db), {**FULL, "door_status": "AJAR"})
    assert r.status_code == 422


def test_out_of_range_humidity_is_422():
    db, _, _ = _world()
    assert _post(_client(db), {**FULL, "humidity": 140}).status_code == 422


def test_unknown_container_is_404():
    db, _, _ = _world()
    db.results[Container] = None
    assert _post(_client(db), FULL).status_code == 404


def test_unregistered_device_is_404():
    db, _, _ = _world(device=False)
    assert _post(_client(db), FULL).status_code == 404


def test_device_of_other_container_is_400():
    db, _, _ = _world(device_container=uuid.uuid4())
    assert _post(_client(db), FULL).status_code == 400


def test_container_without_active_shipment_is_409():
    db, _, _ = _world(assignment=False)
    r = _post(_client(db), FULL)
    assert r.status_code == 409
    assert not db.committed


def test_device_id_is_optional():
    db, _, _ = _world()
    body = {k: v for k, v in FULL.items() if k != "device_id"}
    r = _post(_client(db), body)
    assert r.status_code == 201, r.text
    assert r.json()["reading"]["iot_device_id"] is None
