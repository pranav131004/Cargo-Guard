"""
PATCH /containers/devices/{device_id}: link a registered ESP32 to another
container, on a REAL SQLAlchemy session (in-memory SQLite).

Checks that after the move the device's readings go to the new container
and its active shipment, the old container keeps its history, the error
cases are clear, and officer authentication is still required.
"""
import uuid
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
from app.models.models import Container, ContainerShipment, IoTDevice, SensorReading, Shipment
from app.routers import containers, sensors

KEY = "move-test-key"


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kw):  # test-only: SQLite has no JSONB
    return "JSON"


def reading_body(**extra):
    return {"device_id": "ESP32-01", "temperature": 28.0, "humidity": 60.0,
            "ax": 0.0, "ay": 0.0, "az": 9.80665, "gx": 0.0, "gy": 0.0, "gz": 0.0,
            "door_status": "CLOSED", "gps_valid": False, "latitude": None, "longitude": None, **extra}


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(settings, "device_api_key", KEY)
    monkeypatch.setattr(settings, "sensor_events_auto_process", False)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False)()

    def container_with_shipment(number, active=True):
        c = Container(id=uuid.uuid4(), container_number=number, monitoring_mode="real")
        db.add(c)
        s = None
        if active:
            s = Shipment(id=uuid.uuid4(), shipment_ref=f"SHP-{number}")
            db.add_all([s, ContainerShipment(id=uuid.uuid4(), container_id=c.id, shipment_id=s.id,
                                             assignment_status="active")])
        db.commit()
        return c, s

    old, old_ship = container_with_shipment("CG-CON-002")
    new, new_ship = container_with_shipment("CG-CON-003")
    empty, _ = container_with_shipment("CG-CON-004", active=False)
    db.add(IoTDevice(id=uuid.uuid4(), device_id="ESP32-01", container_id=old.id))
    db.commit()

    app = FastAPI()
    app.include_router(containers.router)
    app.include_router(sensors.router)
    app.dependency_overrides[get_db] = lambda: db
    authed = FastAPI()
    authed.include_router(containers.router)
    authed.include_router(sensors.router)
    authed.dependency_overrides[get_db] = lambda: db
    authed.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=None)

    yield SimpleNamespace(db=db, client=TestClient(authed), anonymous=TestClient(app),
                          old=old, new=new, empty=empty, old_ship=old_ship, new_ship=new_ship)
    db.close()
    engine.dispose()


def post_reading(env, **extra):
    return env.client.post("/sensors/device-readings", headers={"X-Device-Key": KEY}, json=reading_body(**extra))


def test_readings_follow_the_device_to_the_new_container(env):
    assert post_reading(env).status_code == 201                       # before: old container
    r = env.client.patch("/containers/devices/ESP32-01", json={"container_id": str(env.new.id)})
    assert r.status_code == 200, r.text
    assert r.json()["container_id"] == str(env.new.id)

    after = post_reading(env)
    assert after.status_code == 201, after.text
    assert after.json()["container_number"] == "CG-CON-003"

    rows = env.db.query(SensorReading).order_by(SensorReading.recorded_at).all()
    assert [(x.container_id, x.shipment_id) for x in rows] == [
        (env.old.id, env.old_ship.id),                                 # history stays with the old container
        (env.new.id, env.new_ship.id),                                 # new readings: new container + its shipment
    ]
    new_twin = env.client.get(f"/containers/{env.new.id}/digital-twin").json()
    old_twin = env.client.get(f"/containers/{env.old.id}/digital-twin").json()
    assert new_twin["device_status"] == "ONLINE"
    assert [d["device_id"] for d in new_twin["devices"]] == ["ESP32-01"]
    assert old_twin["device_status"] == "NO_DEVICE"


def test_move_to_container_without_shipment_then_readings_wait_for_assignment(env):
    assert env.client.patch("/containers/devices/ESP32-01", json={"container_id": str(env.empty.id)}).status_code == 200
    assert post_reading(env).status_code == 409                        # no active shipment yet: not stored
    assert env.db.query(SensorReading).count() == 0


def test_firmware_container_setting_must_match_after_move(env):
    env.client.patch("/containers/devices/ESP32-01", json={"container_id": str(env.new.id)})
    # CONTAINER_ID still set to the old container in secrets.h -> rejected, nothing stored
    assert post_reading(env, container_id="CG-CON-002").status_code == 400
    assert post_reading(env, container_id="CG-CON-003").status_code == 201


def test_same_container_is_a_no_op(env):
    r = env.client.patch("/containers/devices/ESP32-01", json={"container_id": str(env.old.id)})
    assert r.status_code == 200 and r.json()["container_id"] == str(env.old.id)


def test_unknown_device_or_container(env):
    assert env.client.patch("/containers/devices/ESP32-99", json={"container_id": str(env.new.id)}).status_code == 404
    r = env.client.patch("/containers/devices/ESP32-01", json={"container_id": str(uuid.uuid4())})
    assert r.status_code == 404
    device = env.db.query(IoTDevice).one()
    assert device.container_id == env.old.id                           # unchanged after a failed move
    assert env.client.patch("/containers/devices/ESP32-01", json={"container_id": "not-a-uuid"}).status_code == 422


def test_officer_login_required(env):
    r = env.anonymous.patch("/containers/devices/ESP32-01", json={"container_id": str(env.new.id)})
    assert r.status_code in (401, 403)
    assert env.db.query(IoTDevice).one().container_id == env.old.id
