"""
Tests for the sensor_events table logic: event creation, duplicate
prevention (safe retries), extension without rewriting evidence,
officer acknowledgement / AUTHORISED door openings, and shipment isolation.
"""
import copy
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import (
    Container,
    ContainerShipment,
    SensorEvent,
    SensorEventAcknowledgement,
    SensorReading,
    Shipment,
)
from app.routers import lifecycle, sensors
from app.services import sensor_event_store as store
from app.services.inspection_stages import STAGE_BASELINE, STAGE_DESTINATION
from app.services.sensor_events import (
    ALERT,
    DATA_GAP,
    DOOR_OPEN,
    HIGH_TILT,
    REVIEW,
    TEMPERATURE_ALERT,
    SensorLimits,
)
from tests.test_inspection_stages import T0, FakeSession, _scan

LIMITS = SensorLimits(
    temp_min_c=0, temp_max_c=45, humidity_max_percent=85, tilt_max=15,
    vibration_max=2, data_gap_minutes=30, stop_minutes=60, stop_radius_m=200,
)


@pytest.fixture(autouse=True)
def fixed_limits(monkeypatch):
    monkeypatch.setattr(SensorLimits, "from_settings", classmethod(lambda cls: LIMITS))


def _r(shipment_id, minute, container_id=None, **values):
    base = dict(
        temperature_c=25, humidity_percent=60, door_open=False, tilt=2,
        vibration_level=0.3, latitude=19.07 + minute * 0.01, longitude=72.87,
    )
    base.update(values)
    return SensorReading(
        id=uuid.uuid4(), shipment_id=shipment_id, container_id=container_id,
        recorded_at=T0 + timedelta(minutes=minute), **base,
    )


def _events(db, shipment_id=None):
    rows = db.of(SensorEvent)
    return [e for e in rows if shipment_id is None or e.shipment_id == shipment_id]


# ---------------------------------------------------------------------------
# Creation
# ---------------------------------------------------------------------------

def test_events_are_stored_with_shipment_container_gps_and_readings():
    ship, cont = uuid.uuid4(), uuid.uuid4()
    opening = _r(ship, 20, cont, door_open=True, latitude=19.5, longitude=73.0, temperature_c=31)
    readings = [_r(ship, 0, cont), _r(ship, 10, cont), opening, _r(ship, 30, cont, tilt=40), _r(ship, 40, cont)]
    db = FakeSession(*readings)

    result = store.process_shipment_events(db, ship, LIMITS)

    assert result["created"] == 2 and result["total_events"] == 2
    by_type = {e.event_type: e for e in _events(db)}
    door = by_type[DOOR_OPEN]
    assert door.shipment_id == ship and door.container_id == cont
    assert door.severity == ALERT
    assert door.started_at == opening.recorded_at
    assert (door.latitude, door.longitude) == (19.5, 73.0)
    assert door.event_key == f"DOOR_OPEN:{ship}:{opening.id}"
    assert door.anchor_reading_id == opening.id
    assert str(opening.id) in door.reading_ids
    assert door.readings[0]["temperature_c"] == 31 and door.readings[0]["door_open"] is True
    assert door.ended_at == T0 + timedelta(minutes=30)  # closed at the next reading
    tilt = by_type[HIGH_TILT]
    assert tilt.severity == REVIEW and tilt.peak_value == 40


def test_container_falls_back_to_shipment_assignment():
    ship, cont = uuid.uuid4(), uuid.uuid4()
    assignment = ContainerShipment(
        id=uuid.uuid4(), shipment_id=ship, container_id=cont,
        assigned_at=T0, released_at=None, assignment_status="active",
    )
    db = FakeSession(assignment, _r(ship, 0), _r(ship, 10, door_open=True))
    store.process_shipment_events(db, ship, LIMITS)
    assert _events(db)[0].container_id == cont


# ---------------------------------------------------------------------------
# Duplicate prevention and safe retries
# ---------------------------------------------------------------------------

def test_processing_twice_creates_no_duplicates():
    ship = uuid.uuid4()
    db = FakeSession(_r(ship, 0), _r(ship, 10, door_open=True), _r(ship, 20), _r(ship, 100, temperature_c=60))
    first = store.process_shipment_events(db, ship, LIMITS)
    second = store.process_shipment_events(db, ship, LIMITS)
    third = store.process_shipment_events(db, ship, LIMITS)
    assert first["created"] == 3  # door, data gap, temperature
    assert second == {"created": 0, "extended": 0, "unchanged": 3, "total_events": 3}
    assert third == second
    assert len(_events(db)) == 3
    assert len({e.event_key for e in _events(db)}) == 3


def test_new_readings_extend_an_event_without_rewriting_its_start():
    ship = uuid.uuid4()
    opening = _r(ship, 10, door_open=True, latitude=19.5, longitude=73.0)
    db = FakeSession(_r(ship, 0), opening)
    store.process_shipment_events(db, ship, LIMITS)
    door = _events(db)[0]
    assert door.ended_at is None
    before = (door.id, door.event_key, door.started_at, door.latitude, door.longitude, door.severity)

    db.add(_r(ship, 15, door_open=True))
    db.add(_r(ship, 25, door_open=False))
    result = store.process_shipment_events(db, ship, LIMITS)

    assert result["created"] == 0 and result["extended"] == 1
    assert len(_events(db)) == 1
    assert (door.id, door.event_key, door.started_at, door.latitude, door.longitude, door.severity) == before
    assert door.ended_at == T0 + timedelta(minutes=25)
    assert str(opening.id) == door.reading_ids[0] and len(door.reading_ids) == 3


def test_events_are_never_deleted_when_limits_change():
    ship = uuid.uuid4()
    db = FakeSession(_r(ship, 0), _r(ship, 10, temperature_c=50), _r(ship, 20))
    store.process_shipment_events(db, ship, LIMITS)
    assert [e.event_type for e in _events(db)] == [TEMPERATURE_ALERT]

    relaxed = SensorLimits(**{**LIMITS.as_dict(), "temp_max_c": 60})
    result = store.process_shipment_events(db, ship, relaxed)
    assert result["total_events"] == 1
    assert [e.event_type for e in _events(db)] == [TEMPERATURE_ALERT]


class RacingSession(FakeSession):
    """First commit fails as if another run had just saved the same events."""

    def __init__(self, *rows):
        super().__init__(*rows)
        self.failed = False

    def commit(self):
        if not self.failed:
            self.failed = True
            raise IntegrityError("INSERT", {}, Exception("duplicate key event_key"))
        super().commit()

    def rollback(self):
        # Our pending rows vanish; the "other run's" identical rows remain.
        for r in self.of(SensorEvent):
            self.rows.remove(r)
            other = copy.copy(r)
            other.id = uuid.uuid4()
            self.rows.append(other)


def test_concurrent_run_is_retried_without_duplicates():
    ship = uuid.uuid4()
    db = RacingSession(_r(ship, 0), _r(ship, 10, door_open=True), _r(ship, 20))
    result = store.process_shipment_events(db, ship, LIMITS)
    assert result["created"] == 0 and result["unchanged"] == 1
    assert len(_events(db)) == 1


# ---------------------------------------------------------------------------
# Shipment isolation
# ---------------------------------------------------------------------------

def test_processing_one_shipment_never_touches_another():
    ship_a, ship_b = uuid.uuid4(), uuid.uuid4()
    db = FakeSession(
        _r(ship_a, 0), _r(ship_a, 10),
        _r(ship_b, 0), _r(ship_b, 10, door_open=True), _r(ship_b, 20, tilt=30),
    )
    store.process_shipment_events(db, ship_b, LIMITS)
    b_events = list(_events(db, ship_b))
    result_a = store.process_shipment_events(db, ship_a, LIMITS)
    assert result_a["created"] == 0 and result_a["total_events"] == 0
    assert _events(db, ship_a) == []
    assert _events(db, ship_b) == b_events


# ---------------------------------------------------------------------------
# Endpoints: list, acknowledge, authorise
# ---------------------------------------------------------------------------

OFFICER = SimpleNamespace(id=uuid.uuid4())


@pytest.fixture
def world():
    ship = Shipment(id=uuid.uuid4(), shipment_ref="SHP-1001", created_at=T0)
    other = Shipment(id=uuid.uuid4(), shipment_ref="SHP-2002", created_at=T0)
    db = FakeSession(ship, other)
    app = FastAPI()
    app.include_router(lifecycle.router)
    app.include_router(lifecycle.events_router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: OFFICER
    return SimpleNamespace(db=db, ship=ship, other=other, client=TestClient(app))


def _journey(w):
    """Baseline at 10, destination at 100; a door opening at 30, one before baseline."""
    w.db.add(_scan(w.ship.id, STAGE_BASELINE, minutes=10))
    w.db.add(_scan(w.ship.id, STAGE_DESTINATION, minutes=100))
    for reading in [
        _r(w.ship.id, 0, door_open=True), _r(w.ship.id, 5),
        _r(w.ship.id, 20), _r(w.ship.id, 30, door_open=True), _r(w.ship.id, 40),
        _r(w.other.id, 30, door_open=True), _r(w.other.id, 40),
    ]:
        w.db.add(reading)


def _door_in_transit(body):
    return [e for e in body["events"] if e["event_type"] == DOOR_OPEN and e["in_transit_window"]][0]


def test_process_and_list_events(world):
    w = world
    _journey(w)
    r = w.client.post(f"/shipments/{w.ship.id}/sensor-events/process")
    assert r.status_code == 200 and r.json()["created"] == 2
    again = w.client.post(f"/shipments/{w.ship.id}/sensor-events/process").json()
    assert again["created"] == 0 and again["total_events"] == 2

    body = w.client.get(f"/shipments/{w.ship.id}/sensor-events").json()
    assert len(body["events"]) == 2                      # other shipment's event not listed
    assert sum(e["in_transit_window"] for e in body["events"]) == 1  # one is before baseline
    assert body["status"] == ALERT
    assert body["counts"] == {DOOR_OPEN: 1}
    assert body["unreviewed_count"] == 1
    door = _door_in_transit(body)
    assert door["review_status"] == "UNREVIEWED" and door["acknowledgements"] == []
    assert door["readings"][0]["door_open"] is True


def test_authorise_door_opening_keeps_original_evidence(world):
    w = world
    _journey(w)
    w.client.post(f"/shipments/{w.ship.id}/sensor-events/process")
    door = _door_in_transit(w.client.get(f"/shipments/{w.ship.id}/sensor-events").json())
    row = next(e for e in w.db.of(SensorEvent) if str(e.id) == door["id"])
    before = {k: copy.deepcopy(getattr(row, k)) for k in (
        "event_key", "event_type", "severity", "started_at", "ended_at", "latitude",
        "longitude", "message", "details", "reading_ids", "readings",
    )}

    r = w.client.post(f"/sensor-events/{door['id']}/acknowledge", json={"action": "acknowledged"})
    assert r.status_code == 201 and r.json()["review_status"] == "ACKNOWLEDGED"
    r = w.client.post(
        f"/sensor-events/{door['id']}/acknowledge",
        json={"action": "AUTHORISED", "remarks": "Customs seal check at JNPT, permit 1234"},
    )
    assert r.status_code == 201
    out = r.json()
    assert out["review_status"] == "AUTHORISED"
    assert [a["action"] for a in out["acknowledgements"]] == ["ACKNOWLEDGED", "AUTHORISED"]
    assert out["acknowledgements"][1]["remarks"].startswith("Customs seal check")
    assert out["acknowledgements"][1]["officer_id"] == str(OFFICER.id)

    # Original event untouched, history kept, and re-processing changes nothing
    after = {k: getattr(row, k) for k in before}
    assert after == before
    assert len(w.db.of(SensorEventAcknowledgement)) == 2
    assert w.client.post(f"/shipments/{w.ship.id}/sensor-events/process").json()["created"] == 0

    body = w.client.get(f"/shipments/{w.ship.id}/sensor-events").json()
    assert body["status"] == REVIEW  # authorised door is no longer an ALERT
    assert body["unreviewed_count"] == 0


@pytest.mark.parametrize("payload,detail", [
    ({"action": "AUTHORISED"}, "Remarks are required"),
    ({"action": "AUTHORISED", "remarks": "  "}, "Remarks are required"),
    ({"action": "DELETE"}, "action must be one of"),
])
def test_invalid_acknowledgements_are_rejected(world, payload, detail):
    w = world
    _journey(w)
    w.client.post(f"/shipments/{w.ship.id}/sensor-events/process")
    door = _door_in_transit(w.client.get(f"/shipments/{w.ship.id}/sensor-events").json())
    r = w.client.post(f"/sensor-events/{door['id']}/acknowledge", json=payload)
    assert r.status_code == 422 and detail in r.json()["detail"]
    assert w.db.of(SensorEventAcknowledgement) == []


def test_only_door_events_can_be_authorised(world):
    w = world
    for reading in [_r(w.ship.id, 0), _r(w.ship.id, 100)]:  # data gap only
        w.db.add(reading)
    w.client.post(f"/shipments/{w.ship.id}/sensor-events/process")
    event = w.client.get(f"/shipments/{w.ship.id}/sensor-events").json()["events"][0]
    assert event["event_type"] == DATA_GAP
    r = w.client.post(f"/sensor-events/{event['id']}/acknowledge", json={"action": "AUTHORISED", "remarks": "ok fine"})
    assert r.status_code == 422 and "Only a DOOR_OPEN" in r.json()["detail"]
    r = w.client.post(f"/sensor-events/{event['id']}/acknowledge", json={"action": "ACKNOWLEDGED"})
    assert r.status_code == 201


def test_unknown_event_and_shipment_404(world):
    assert world.client.post(f"/sensor-events/{uuid.uuid4()}/acknowledge", json={"action": "ACKNOWLEDGED"}).status_code == 404
    assert world.client.get(f"/sensor-events/{uuid.uuid4()}").status_code == 404
    assert world.client.post(f"/shipments/{uuid.uuid4()}/sensor-events/process").status_code == 404


# ---------------------------------------------------------------------------
# Automatic processing when the ESP32 sends a reading
# ---------------------------------------------------------------------------

def test_device_reading_creates_event_automatically(monkeypatch):
    monkeypatch.setattr(settings, "device_api_key", "k")
    monkeypatch.setattr(settings, "sensor_events_auto_process", True)
    ship = Shipment(id=uuid.uuid4(), shipment_ref="SHP-1001", created_at=T0)
    cont = Container(id=uuid.uuid4(), container_number="CONT-001")
    assignment = ContainerShipment(
        id=uuid.uuid4(), shipment_id=ship.id, container_id=cont.id,
        assigned_at=T0, released_at=None, assignment_status="active",
    )
    db = FakeSession(ship, cont, assignment)
    app = FastAPI()
    app.include_router(sensors.router)
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)

    payload = {"container_id": "CONT-001", "door_status": "OPEN", "latitude": 19.07, "longitude": 72.87, "temperature": 28}
    for _ in range(2):  # the same kind of reading twice: still one door event
        r = client.post("/sensors/device-readings", json=payload, headers={"X-Device-Key": "k"})
        assert r.status_code == 201, r.text

    events = db.of(SensorEvent)
    assert [e.event_type for e in events] == [DOOR_OPEN]
    assert events[0].shipment_id == ship.id and events[0].container_id == cont.id
    assert len(events[0].reading_ids) == 2
