"""
Missing sensor data in the combined lifecycle assessment.

  - container HAS a registered sensor device and NO readings in the transit
    window -> INCOMPLETE "SENSOR DATA UNAVAILABLE - MANUAL REVIEW REQUIRED"
    -> MANUAL_INSPECTION (existing rule 3), never SUSPICIOUS;
  - no registered device -> unchanged INFO "No sensor readings";
  - readings present (even with gaps) -> no "unavailable" factor;
  - missing data is never shown as normal (checks stay NOT_AVAILABLE).
"""
import uuid

from app.models.models import IoTDevice
from app.services.inspection_stages import STAGE_BASELINE, STAGE_DESTINATION
from app.services.lifecycle_risk import (
    INCOMPLETE,
    INFO,
    SENSOR_DATA_UNAVAILABLE,
    assess_lifecycle,
)
from tests.test_lifecycle_report import (  # noqa: F401 (fixtures)
    _add_scan,
    _ev,
    _kinds,
    _reading,
    fixed_limits,
    knife,
    world,
)


def _factor(result, factor_id):
    return next((f for f in result["factors"] if f["factor_id"] == factor_id), None)


def test_registered_device_without_readings_requires_manual_review():
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_reading_count=0, sensor_sources={},
                                  has_registered_device=True))
    assert result["verdict"] == "MANUAL_INSPECTION"
    f = _factor(result, "sensor_data_unavailable")
    assert f["level"] == INCOMPLETE
    assert f["title"] == SENSOR_DATA_UNAVAILABLE
    assert any("not a detected anomaly" in fact for fact in f["facts"])
    checks = {c["check"]: c["status"] for c in result["checks"]}
    assert checks["Door monitoring"] == "NOT_AVAILABLE"        # never "OK"
    assert checks["Tilt / vibration"] == "NOT_AVAILABLE"
    assert "NO_SENSOR_DATA" not in _kinds(result)               # not both


def test_missing_sensor_data_alone_never_makes_a_shipment_suspicious():
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_reading_count=0, sensor_sources={},
                                  has_registered_device=True))
    assert result["verdict"] != "SUSPICIOUS"


def test_without_registered_device_behaviour_is_unchanged():
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_reading_count=0, sensor_sources={},
                                  has_registered_device=False))
    assert result["verdict"] == "SAFE"
    assert "NO_SENSOR_DATA" in _kinds(result, INFO)
    assert _factor(result, "sensor_data_unavailable") is None


def test_readings_present_means_no_unavailable_factor():
    result = assess_lifecycle(_ev(base=[], dest=[], has_registered_device=True))
    assert result["verdict"] == "SAFE"
    assert _factor(result, "sensor_data_unavailable") is None


def test_wifi_gaps_are_data_gap_events_not_suspicious():
    gap = {"id": uuid.uuid4(), "event_type": "DATA_GAP", "severity": "REVIEW",
           "started_at": None, "ended_at": None, "message": "No reading for 45 min",
           "review_status": "UNREVIEWED"}
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_reading_count=12,
                                  sensor_events=[gap], has_registered_device=True))
    assert result["verdict"] == "MANUAL_INSPECTION"
    assert _factor(result, "sensor_data_unavailable") is None


def test_existing_rules_still_win_a_confident_undeclared_knife_is_suspicious():
    from tests.test_lifecycle_report import _comparison
    result = assess_lifecycle(_ev(
        base=[], dest=[knife()], sensor_reading_count=0, sensor_sources={},
        has_registered_device=True,
        invoice_comparison=_comparison(undeclared=("knife",))))
    assert result["verdict"] == "SUSPICIOUS"


# --- through the real inspection report ---------------------------------------

def test_inspection_report_flags_unavailable_sensor_data_for_registered_device(world):
    w = world
    w.db.rows.append(IoTDevice(id=uuid.uuid4(), device_id="ESP32-01", container_id=w.cont.id))
    _add_scan(w.db, w.ship, STAGE_BASELINE, 10, [])
    _add_scan(w.db, w.ship, STAGE_DESTINATION, 60, [])
    body = w.client.get(f"/shipments/{w.ship.id}/inspection-report").json()
    titles = [f["title"] for f in body["assessment"]["factors"]]
    assert SENSOR_DATA_UNAVAILABLE in titles
    assert body["assessment"]["verdict"] == "MANUAL_INSPECTION"


def test_inspection_report_without_device_keeps_info_only(world):
    w = world
    _add_scan(w.db, w.ship, STAGE_BASELINE, 10, [])
    _add_scan(w.db, w.ship, STAGE_DESTINATION, 60, [])
    body = w.client.get(f"/shipments/{w.ship.id}/inspection-report").json()
    titles = [f["title"] for f in body["assessment"]["factors"]]
    assert SENSOR_DATA_UNAVAILABLE not in titles
    assert "No sensor readings for the transit period" in titles


def test_inspection_report_with_readings_in_window_has_no_unavailable_factor(world):
    w = world
    w.db.rows.append(IoTDevice(id=uuid.uuid4(), device_id="ESP32-01", container_id=w.cont.id))
    _add_scan(w.db, w.ship, STAGE_BASELINE, 10, [])
    for minute in (20, 30, 40):
        w.db.rows.append(_reading(w.ship.id, minute, w.cont.id))
    _add_scan(w.db, w.ship, STAGE_DESTINATION, 60, [])
    body = w.client.get(f"/shipments/{w.ship.id}/inspection-report").json()
    titles = [f["title"] for f in body["assessment"]["factors"]]
    assert SENSOR_DATA_UNAVAILABLE not in titles
