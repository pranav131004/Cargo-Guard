"""
Tests for Step 2 of the shipment lifecycle:
baseline vs destination detection diff, and in-transit sensor events.
"""
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Detection, SensorReading, Shipment
from app.routers import lifecycle
from app.services.detection_diff import (
    NEWLY_DETECTED,
    NO_LONGER_DETECTED,
    PERSISTENT,
    compute_detection_diff,
)
from app.services.inspection_stages import STAGE_BASELINE, STAGE_DESTINATION
from app.services.sensor_events import (
    ALERT,
    DATA_GAP,
    DOOR_OPENED,
    HUMIDITY_HIGH,
    LONG_STOP,
    NOT_AVAILABLE,
    OK,
    REVIEW,
    TEMPERATURE_HIGH,
    TEMPERATURE_LOW,
    TILT_HIGH,
    VIBRATION_HIGH,
    SensorLimits,
    analyse_sensor_events,
    in_window,
)
from tests.test_inspection_stages import T0, FakeSession, _scan

LIMITS = SensorLimits(
    temp_min_c=0, temp_max_c=45, humidity_max_percent=85, tilt_max=15,
    vibration_max=2, data_gap_minutes=30, stop_minutes=60, stop_radius_m=200,
)


def _det(label, conf=0.9, prohibited=True, scan_id=None):
    return Detection(
        id=uuid.uuid4(), scan_id=scan_id, item_label=label, confidence=conf,
        bbox_x=0.1, bbox_y=0.1, bbox_width=0.1, bbox_height=0.1, is_prohibited=prohibited,
    )


def _r(minute, shipment_id=None, **values):
    base = dict(
        temperature_c=25, humidity_percent=60, door_open=False, tilt=2,
        vibration_level=0.3, latitude=19.07 + minute * 0.01, longitude=72.87,
    )
    base.update(values)
    return SensorReading(
        id=uuid.uuid4(), shipment_id=shipment_id or uuid.uuid4(), container_id=None,
        recorded_at=T0 + timedelta(minutes=minute), **base,
    )


# ---------------------------------------------------------------------------
# Detection diff
# ---------------------------------------------------------------------------

def test_diff_three_categories():
    baseline = [_det("Scissor"), _det("Utility_Knife")]
    destination = [_det("Scissor", 0.8), _det("Scissor", 0.7), _det("Folding_Knife", 0.5)]
    rows = compute_detection_diff(baseline, destination)
    by = {r["item_label"]: r for r in rows}
    assert by["Folding_Knife"]["status"] == NEWLY_DETECTED
    assert by["Folding_Knife"]["baseline_count"] == 0 and by["Folding_Knife"]["destination_count"] == 1
    assert by["Scissor"]["status"] == PERSISTENT and by["Scissor"]["count_change"] == 1
    assert by["Utility_Knife"]["status"] == NO_LONGER_DETECTED
    assert [r["status"] for r in rows] == [NEWLY_DETECTED, PERSISTENT, NO_LONGER_DETECTED]


def test_diff_accepts_dicts_and_empty_scans():
    assert compute_detection_diff([], []) == []
    rows = compute_detection_diff([], [{"item_label": "Scissor", "confidence": 0.6, "is_prohibited": True}])
    assert rows[0]["status"] == NEWLY_DETECTED
    assert rows[0]["destination_max_confidence"] == 0.6


# ---------------------------------------------------------------------------
# Sensor events
# ---------------------------------------------------------------------------

def test_no_readings_is_not_available():
    out = analyse_sensor_events([], LIMITS)
    assert out["status"] == NOT_AVAILABLE and out["events"] == []


def test_normal_journey_is_ok():
    out = analyse_sensor_events([_r(m) for m in range(0, 100, 10)], LIMITS)
    assert out["status"] == OK
    assert out["events"] == []
    assert out["reading_count"] == 10


def test_door_opening_is_one_alert_with_time_and_place():
    readings = [
        _r(0), _r(10),
        _r(20, door_open=True, latitude=19.5, longitude=73.0),
        _r(25, door_open=True), _r(35, door_open=False), _r(45),
    ]
    out = analyse_sensor_events(list(reversed(readings)), LIMITS)  # order must not matter
    doors = [e for e in out["events"] if e["event_type"] == DOOR_OPENED]
    assert len(doors) == 1
    door = doors[0]
    assert door["severity"] == ALERT
    assert door["started_at"] == T0 + timedelta(minutes=20)
    assert door["ended_at"] == T0 + timedelta(minutes=35)
    assert (door["latitude"], door["longitude"]) == (19.5, 73.0)
    assert "15 min" in door["message"]
    assert out["status"] == ALERT


def test_two_openings_and_open_at_end():
    readings = [_r(0, door_open=True), _r(10), _r(20, door_open=True)]
    doors = [e for e in analyse_sensor_events(readings, LIMITS)["events"] if e["event_type"] == DOOR_OPENED]
    assert len(doors) == 2
    assert doors[1]["ended_at"] is None
    assert "no CLOSED reading" in doors[1]["message"]


def test_back_to_back_high_temperature_is_one_event():
    readings = [
        _r(0), _r(10, temperature_c=50), _r(20, temperature_c=None), _r(30, temperature_c=55),
        _r(40), _r(50, temperature_c=47),
    ]
    events = [e for e in analyse_sensor_events(readings, LIMITS)["events"] if e["event_type"] == TEMPERATURE_HIGH]
    assert len(events) == 2
    assert events[0]["peak_value"] == 55 and events[0]["reading_count"] == 2
    assert events[0]["severity"] == REVIEW


@pytest.mark.parametrize("values,event_type", [
    ({"temperature_c": -5}, TEMPERATURE_LOW),
    ({"humidity_percent": 95}, HUMIDITY_HIGH),
    ({"tilt": 30}, TILT_HIGH),
    ({"vibration_level": 4.5}, VIBRATION_HIGH),
])
def test_each_limit_creates_a_review_event(values, event_type):
    out = analyse_sensor_events([_r(0), _r(10, **values), _r(20)], LIMITS)
    assert [e["event_type"] for e in out["events"]] == [event_type]
    assert out["status"] == REVIEW


def test_data_gap():
    out = analyse_sensor_events([_r(0), _r(10), _r(100)], LIMITS)
    gaps = [e for e in out["events"] if e["event_type"] == DATA_GAP]
    assert len(gaps) == 1 and gaps[0]["gap_minutes"] == 90


def test_long_stop_only_when_stationary():
    parked = [_r(m, latitude=19.0, longitude=72.8 + m * 1e-6) for m in range(0, 100, 10)]
    out = analyse_sensor_events(parked, LIMITS)
    stops = [e for e in out["events"] if e["event_type"] == LONG_STOP]
    assert len(stops) == 1 and stops[0]["stop_minutes"] == 90
    moving = [_r(m) for m in range(0, 100, 10)]  # ~1.1 km per 10 min
    assert analyse_sensor_events(moving, LIMITS)["events"] == []


def test_in_window():
    readings = [_r(0), _r(10), _r(20), _r(30)]
    inside = in_window(readings, T0 + timedelta(minutes=10), T0 + timedelta(minutes=20))
    assert [r.recorded_at for r in inside] == [T0 + timedelta(minutes=10), T0 + timedelta(minutes=20)]
    assert len(in_window(readings, None, None)) == 4


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@pytest.fixture
def world():
    ship = Shipment(id=uuid.uuid4(), shipment_ref="SHP-1001", created_at=T0)
    other = Shipment(id=uuid.uuid4(), shipment_ref="SHP-2002", created_at=T0)
    db = FakeSession(ship, other)
    app = FastAPI()
    app.include_router(lifecycle.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=uuid.uuid4())
    return SimpleNamespace(db=db, ship=ship, other=other, client=TestClient(app))


def _add_scan(w, shipment, stage, minutes, labels):
    scan = _scan(shipment.id, stage, minutes=minutes)
    w.db.add(scan)
    for label in labels:
        w.db.add(_det(label, scan_id=scan.id))
    return scan


def test_detection_diff_endpoint_uses_first_baseline_and_latest_destination(world):
    w = world
    _add_scan(w, w.other, STAGE_DESTINATION, 1, ["Straight_Knife"])  # other shipment
    first = _add_scan(w, w.ship, STAGE_BASELINE, 10, ["Scissor"])
    _add_scan(w, w.ship, STAGE_BASELINE, 20, ["Scissor", "Utility_Knife"])
    _add_scan(w, w.ship, STAGE_DESTINATION, 500, ["Scissor"])
    latest = _add_scan(w, w.ship, STAGE_DESTINATION, 600, ["Scissor", "Folding_Knife"])

    r = w.client.get(f"/shipments/{w.ship.id}/detection-diff")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "success"
    assert body["baseline_scan"]["id"] == str(first.id)
    assert body["destination_scan"]["id"] == str(latest.id)
    labels = {row["item_label"]: row["status"] for row in body["rows"]}
    assert labels == {"Folding_Knife": NEWLY_DETECTED, "Scissor": PERSISTENT}
    assert body["newly_detected"] == 1 and body["persistent"] == 1
    assert "not proof" in body["note"]


def test_detection_diff_not_available_without_destination(world):
    _add_scan(world, world.ship, STAGE_BASELINE, 10, [])
    body = world.client.get(f"/shipments/{world.ship.id}/detection-diff").json()
    assert body["status"] == "not_available"
    assert "destination scan" in body["message"]
    assert body["rows"] == []


def test_detection_diff_rejects_other_shipments_scan(world):
    w = world
    _add_scan(w, w.ship, STAGE_BASELINE, 10, [])
    foreign = _add_scan(w, w.other, STAGE_DESTINATION, 50, ["Scissor"])
    r = w.client.get(f"/shipments/{w.ship.id}/detection-diff", params={"destination_scan_id": str(foreign.id)})
    assert r.status_code == 404


def test_detection_diff_unknown_shipment_404(world):
    assert world.client.get(f"/shipments/{uuid.uuid4()}/detection-diff").status_code == 404


def test_sensor_events_endpoint_uses_transit_window_and_shipment(world):
    w = world
    _add_scan(w, w.ship, STAGE_BASELINE, 10, [])
    _add_scan(w, w.ship, STAGE_DESTINATION, 100, [])
    for reading in [
        _r(5, w.ship.id, door_open=True),       # before baseline: ignored
        _r(20, w.ship.id), _r(30, w.ship.id, door_open=True), _r(40, w.ship.id),
        _r(150, w.ship.id, door_open=True),     # after destination: ignored
        _r(50, w.other.id, door_open=True),     # other shipment: ignored
    ]:
        w.db.add(reading)

    r = w.client.get(f"/shipments/{w.ship.id}/sensor-events")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["window"]["start_source"] == "baseline_scan"
    assert body["window"]["end_source"] == "destination_scan"
    assert body["reading_count"] == 3
    assert body["status"] == ALERT
    doors = [e for e in body["events"] if e["event_type"] == DOOR_OPENED]
    assert len(doors) == 1


def test_sensor_events_before_any_scan_use_all_readings(world):
    w = world
    w.db.add(_r(0, w.ship.id))
    body = w.client.get(f"/shipments/{w.ship.id}/sensor-events").json()
    assert body["window"]["start_source"] == "none" and body["window"]["end_source"] == "now"
    assert body["status"] == OK and body["reading_count"] == 1
