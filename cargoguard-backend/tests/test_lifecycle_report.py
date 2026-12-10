"""
Tests for Step 3: combined lifecycle risk assessment and inspection report.
"""
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import (
    Container,
    ContainerShipment,
    Detection,
    InspectionHistory,
    RiskAssessment,
    ScanComparison,
    SensorEventAcknowledgement,
    SensorEvent,
    SensorReading,
    Shipment,
    ShipmentInvoice,
)
from app.routers import lifecycle
from app.schemas.invoice import InvoiceComparisonOut
from app.services import sensor_event_store as store
from app.services.detection_diff import compute_detection_diff
from app.services.inspection_stages import STAGE_BASELINE, STAGE_DESTINATION
from app.services.lifecycle_risk import (
    HIGH,
    INCOMPLETE,
    INFO,
    LOW,
    MEDIUM,
    LifecycleEvidence,
    assess_lifecycle,
)
from app.services.sensor_events import SensorLimits
from tests.test_inspection_stages import T0, FakeSession, _scan

LIMITS = SensorLimits(
    temp_min_c=0, temp_max_c=45, humidity_max_percent=85, tilt_max=15,
    vibration_max=2, data_gap_minutes=30, stop_minutes=60, stop_radius_m=200,
)


@pytest.fixture(autouse=True)
def fixed_limits(monkeypatch):
    monkeypatch.setattr(SensorLimits, "from_settings", classmethod(lambda cls: LIMITS))


def knife(conf=0.91, label="Straight_Knife"):
    return {"item_label": label, "confidence": conf, "is_prohibited": True,
            "bbox_x": 0.5, "bbox_y": 0.5, "bbox_width": 0.1, "bbox_height": 0.1}


def _comparison(undeclared=(), declared=(), not_verified=("Laptop", "Mobile Phone"), discrepancies=()):
    return InvoiceComparisonOut(
        status="success",
        lines=[
            {"item": n, "status": "NEEDS_VERIFICATION", "reason_code": "NO_MODEL_FOR_CATEGORY", "reason": "x"}
            for n in not_verified
        ] + [
            {"item": "Knives", "status": "MATCHED", "reason_code": "DETECTED_BY_YOLO", "reason": "x",
             "evidence": [_item(l)]}
            for l in declared
        ],
        undeclared=[
            {"detected": _item(l), "status": "UNDECLARED", "reason": f"{l} not declared"} for l in undeclared
        ],
        discrepancies=[{"kind": "weight", "message": m} for m in discrepancies],
    )


def _item(label):
    return {"name": label, "canonical_name": "knife", "source": "YOLO", "model": "m",
            "score_type": "detector_confidence", "confidence": 0.9, "is_prohibited": True,
            "validation_status": "validated_on_baggage"}


SSIM_SAME = SimpleNamespace(status="success", similarity_percentage=98.5, changed_region_count=0,
                            reference_source="baseline_scan", message=None)
SSIM_CHANGED = SimpleNamespace(status="success", similarity_percentage=72.0, changed_region_count=4,
                               reference_source="baseline_scan", message=None)


def door(review="UNREVIEWED"):
    return {"id": uuid.uuid4(), "event_type": "DOOR_OPEN", "severity": "ALERT", "started_at": T0,
            "latitude": 19.07, "longitude": 72.87, "message": "Container door opened during transit",
            "review_status": review}


def _ev(base=(), dest=(), **kw):
    base, dest = list(base) if base is not None else None, list(dest) if dest is not None else None
    defaults = dict(
        has_invoice=True,
        invoice_comparison=_comparison(),
        baseline_detections=base,
        destination_detections=dest,
        ssim=SSIM_SAME,
        diff_rows=compute_detection_diff(base or [], dest or []) if base is not None and dest is not None else [],
        sensor_reading_count=10,
        sensor_sources={"real": 10},
        sensor_events=[],
    )
    defaults.update(kw)
    return LifecycleEvidence(**defaults)


def _kinds(result, level=None):
    return [f["kind"] for f in result["factors"] if level is None or f["level"] == level]


# ---------------------------------------------------------------------------
# Combined assessment (pure)
# ---------------------------------------------------------------------------

def test_spec_example_is_suspicious_and_knife_is_counted_once():
    result = assess_lifecycle(_ev(
        base=[], dest=[knife(0.91), knife(0.80), knife(0.66)],
        invoice_comparison=_comparison(undeclared=["Straight_Knife"]),
        ssim=SSIM_CHANGED, sensor_events=[door()],
    ))
    assert result["verdict"] == "SUSPICIOUS"
    assert result["decision_rule"].startswith("1:")
    objects = [f for f in result["factors"] if f["kind"] == "PROHIBITED_OBJECT"]
    assert len(objects) == 1  # detection + undeclared + newly detected = ONE factor
    facts = " | ".join(objects[0]["facts"])
    assert "3 x Straight_Knife" in facts and "UNDECLARED" in facts and "newly detected" in facts
    assert objects[0]["level"] == HIGH and set(objects[0]["modules"]) == {"yolo", "invoice", "detection_diff"}
    assert "IMAGE_CHANGED" in _kinds(result, LOW)
    assert "UNAUTHORISED_DOOR_OPENING" in _kinds(result, MEDIUM)
    assert "NOT_VERIFIED" in _kinds(result, INFO)
    checks = {c["check"]: c["status"] for c in result["checks"]}
    assert checks == {
        "YOLO detection": "ALERT", "Detection difference": "REVIEW", "Invoice verification": "ALERT",
        "SSIM comparison": "REVIEW", "Door monitoring": "ALERT", "GPS / tracking": "OK",
        "Temperature / humidity": "OK", "Tilt / vibration": "OK",
    }
    assert result["reasons"][0] == "Prohibited object: Straight_Knife"


def test_clean_complete_lifecycle_is_safe():
    result = assess_lifecycle(_ev(base=[], dest=[]))
    assert result["verdict"] == "SAFE"
    assert result["assessment_stage"] == "COMPLETE"
    assert _kinds(result) == ["NOT_VERIFIED"]  # info only
    assert any("not verified" in f for f in result["factors"][0]["facts"])


def test_door_plus_xray_change_is_suspicious_rule_2():
    result = assess_lifecycle(_ev(base=[], dest=[], ssim=SSIM_CHANGED, sensor_events=[door()]))
    assert result["verdict"] == "SUSPICIOUS"
    assert result["decision_rule"].startswith("2:")


def test_door_alone_needs_manual_inspection():
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_events=[door()]))
    assert result["verdict"] == "MANUAL_INSPECTION"


def test_authorised_door_is_info_only():
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_events=[door("AUTHORISED")]))
    assert result["verdict"] == "SAFE"
    assert "AUTHORISED_DOOR_OPENING" in _kinds(result, INFO)
    assert {c["check"]: c["status"] for c in result["checks"]}["Door monitoring"] == "INFO"
    changed = assess_lifecycle(_ev(base=[], dest=[], ssim=SSIM_CHANGED, sensor_events=[door("AUTHORISED")]))
    assert changed["verdict"] == "MANUAL_INSPECTION"  # rule 2 needs an UNAUTHORISED door


def test_low_confidence_knife_needs_manual_inspection():
    result = assess_lifecycle(_ev(base=[], dest=[knife(0.3)],
                                  invoice_comparison=_comparison(undeclared=["Straight_Knife"])))
    assert result["verdict"] == "MANUAL_INSPECTION"
    assert _kinds(result, MEDIUM) == ["PROHIBITED_OBJECT"]


def test_declared_knife_is_not_suspicious_by_itself():
    result = assess_lifecycle(_ev(base=[knife()], dest=[knife()],
                                  invoice_comparison=_comparison(declared=["Straight_Knife"])))
    assert result["verdict"] == "MANUAL_INSPECTION"
    obj = [f for f in result["factors"] if f["kind"] == "PROHIBITED_OBJECT"][0]
    assert obj["level"] == MEDIUM and "Declared in the invoice" in obj["facts"]
    assert "Also detected in the baseline scan (persistent)" in obj["facts"]


def test_object_no_longer_detected():
    result = assess_lifecycle(_ev(base=[knife(label="Scissor")], dest=[]))
    assert result["verdict"] == "MANUAL_INSPECTION"
    assert "OBJECT_NO_LONGER_DETECTED" in _kinds(result, MEDIUM)


def test_missing_destination_is_provisional():
    result = assess_lifecycle(_ev(base=[], dest=None, ssim=None))
    assert result["verdict"] == "MANUAL_INSPECTION"
    assert result["assessment_stage"] == "BASELINE_ONLY"
    assert "MISSING_EVIDENCE" in _kinds(result, INCOMPLETE)
    checks = {c["check"]: c["status"] for c in result["checks"]}
    assert checks["SSIM comparison"] == "NOT_AVAILABLE" and checks["Detection difference"] == "NOT_AVAILABLE"


def test_missing_invoice_and_failed_ssim_are_incomplete():
    result = assess_lifecycle(_ev(base=[], dest=[], has_invoice=False, invoice_comparison=None,
                                  ssim=SimpleNamespace(status="failed", message="bad image")))
    ids = [f["factor_id"] for f in result["factors"] if f["level"] == INCOMPLETE]
    assert set(ids) == {"missing_invoice", "ssim_missing"}
    assert result["verdict"] == "MANUAL_INSPECTION"


def test_no_sensor_data_is_reported_but_does_not_block_safe():
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_reading_count=0, sensor_sources={}))
    assert result["verdict"] == "SAFE"
    assert "NO_SENSOR_DATA" in _kinds(result, INFO)
    checks = {c["check"]: c["status"] for c in result["checks"]}
    assert checks["Door monitoring"] == "NOT_AVAILABLE"


def test_sensor_groups_are_one_factor_each():
    events = [
        {"id": uuid.uuid4(), "event_type": t, "severity": "REVIEW", "started_at": T0, "message": t,
         "review_status": "UNREVIEWED"}
        for t in ("HIGH_TILT", "HIGH_VIBRATION", "HIGH_TILT", "DATA_GAP", "TEMPERATURE_ALERT")
    ]
    result = assess_lifecycle(_ev(base=[], dest=[], sensor_events=events))
    assert sorted(_kinds(result, LOW)) == ["ENVIRONMENT_EVENT", "HANDLING_EVENT", "TRACKING_EVENT"]
    handling = [f for f in result["factors"] if f["kind"] == "HANDLING_EVENT"][0]
    assert len(handling["facts"]) == 3 and len(handling["event_ids"]) == 3
    assert result["verdict"] == "MANUAL_INSPECTION"


# ---------------------------------------------------------------------------
# Report endpoint (full chain with the fake DB)
# ---------------------------------------------------------------------------

def _reading(ship, minute, cont, **values):
    base = dict(temperature_c=28, humidity_percent=65, door_open=False, tilt=3,
                vibration_level=0.2, latitude=19.07 + minute * 0.01, longitude=72.87)
    base.update(values)
    return SensorReading(id=uuid.uuid4(), shipment_id=ship, container_id=cont, data_source="real",
                         recorded_at=T0 + timedelta(minutes=minute), **base)


def _add_scan(db, ship, stage, minutes, detections, level="low", score=5):
    scan = _scan(ship.id, stage, minutes=minutes)
    db.add(scan)
    for d in detections:
        db.add(Detection(id=uuid.uuid4(), scan_id=scan.id, **d))
    db.add(RiskAssessment(id=uuid.uuid4(), shipment_id=ship.id, scan_id=scan.id, risk_level=level,
                          risk_score=score, reasons=[], inconsistencies=[], created_at=T0))
    return scan


@pytest.fixture
def world():
    ship = Shipment(id=uuid.uuid4(), shipment_ref="SHP-1001", exporter_name="ABC Electronics",
                    origin_country="India", destination_country="Germany",
                    declared_weight_kg=120, created_at=T0)
    other = Shipment(id=uuid.uuid4(), shipment_ref="SHP-2002", created_at=T0)
    cont = Container(id=uuid.uuid4(), container_number="CONT-001", status="registered",
                     monitoring_mode="real")
    db = FakeSession(
        ship, other, cont,
        ContainerShipment(id=uuid.uuid4(), shipment_id=ship.id, container_id=cont.id,
                          assigned_at=T0, released_at=None, assignment_status="active"),
        ShipmentInvoice(id=uuid.uuid4(), shipment_id=ship.id, invoice_number="INV-501", source="ocr",
                        items=[{"item_name": "Laptop", "quantity": 10},
                               {"item_name": "Mobile Phone", "quantity": 20},
                               {"item_name": "Camera", "quantity": 5},
                               {"item_name": "Power Bank", "quantity": 10}],
                        created_at=T0, updated_at=T0),
    )
    app = FastAPI()
    app.include_router(lifecycle.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=uuid.uuid4())
    return SimpleNamespace(db=db, ship=ship, other=other, cont=cont, client=TestClient(app))


def test_report_after_baseline_only(world):
    w = world
    _add_scan(w.db, w.ship, STAGE_BASELINE, 10, [])
    body = w.client.get(f"/shipments/{w.ship.id}/inspection-report").json()
    assert body["lifecycle_status"] == "BASELINE_INSPECTED"
    assert body["container"]["container_number"] == "CONT-001"
    assert body["assessment"]["verdict"] == "MANUAL_INSPECTION"
    assert body["assessment"]["assessment_stage"] == "BASELINE_ONLY"
    stages = {s["stage"]: s["status"] for s in body["timeline"]}
    assert stages["Invoice processing"] == "COMPLETED" and stages["Destination inspection"] == "PENDING"
    assert body["destination"] is None


def test_full_lifecycle_report(world):
    w = world
    base = _add_scan(w.db, w.ship, STAGE_BASELINE, 10, [])
    for r in [
        _reading(w.ship.id, 20, w.cont.id), _reading(w.ship.id, 30, w.cont.id, door_open=True),
        _reading(w.ship.id, 40, w.cont.id),
    ]:
        w.db.add(r)
    # another shipment's door opening must not appear
    w.db.add(_reading(w.other.id, 30, None, door_open=True))
    store.process_shipment_events(w.db, w.ship.id, LIMITS)
    store.process_shipment_events(w.db, w.other.id, LIMITS)

    dest = _add_scan(w.db, w.ship, STAGE_DESTINATION, 100, [
        {"item_label": "Straight_Knife", "confidence": 0.86, "is_prohibited": True,
         "bbox_x": 0.5, "bbox_y": 0.5, "bbox_width": 0.1, "bbox_height": 0.1},
    ], level="high", score=50)
    w.db.add(ScanComparison(id=uuid.uuid4(), scan_id=dest.id, reference_scan_id=base.id,
                            reference_source="baseline_scan", status="success", ssim_score=0.72,
                            similarity_percentage=72.0, changed_region_count=4, difference_regions=[],
                            was_resized=False, created_at=T0 + timedelta(minutes=100)))

    r = w.client.get(f"/shipments/{w.ship.id}/inspection-report")
    assert r.status_code == 200, r.text
    body = r.json()
    a = body["assessment"]
    assert a["verdict"] == "SUSPICIOUS" and a["assessment_stage"] == "COMPLETE"
    assert body["lifecycle_status"] == "ARRIVED_INSPECTED"
    assert [f["kind"] for f in a["factors"]].count("PROHIBITED_OBJECT") == 1
    knife_factor = [f for f in a["factors"] if f["kind"] == "PROHIBITED_OBJECT"][0]
    assert any("UNDECLARED" in f for f in knife_factor["facts"])
    assert any("newly detected" in f for f in knife_factor["facts"])
    assert "UNAUTHORISED_DOOR_OPENING" in [f["kind"] for f in a["factors"]]
    assert "IMAGE_CHANGED" in [f["kind"] for f in a["factors"]]
    assert body["destination"]["scan_verdict"] == "SUSPICIOUS"   # per-scan verdict kept
    assert body["baseline"]["scan_verdict"] == "SAFE"
    assert body["destination"]["ssim_comparison"]["similarity_percentage"] == 72.0
    assert body["detection_diff"]["rows"][0]["status"] == "NEWLY_DETECTED"
    assert len(body["sensors"]["events"]) == 1                    # isolation
    assert body["sensors"]["data_sources"] == {"real": 3}
    not_verified = [f for f in a["factors"] if f["kind"] == "NOT_VERIFIED"][0]
    assert len(not_verified["facts"]) == 4

    # Officer authorises the door opening: it stops counting as evidence of tampering
    event = w.db.of(SensorEvent)[0] if w.db.of(SensorEvent)[0].shipment_id == w.ship.id else w.db.of(SensorEvent)[1]
    w.db.add(SensorEventAcknowledgement(id=uuid.uuid4(), event_id=event.id, officer_id=uuid.uuid4(),
                                        action="AUTHORISED", remarks="Customs check", created_at=T0))
    body = w.client.get(f"/shipments/{w.ship.id}/inspection-report").json()
    assert "AUTHORISED_DOOR_OPENING" in [f["kind"] for f in body["assessment"]["factors"]]
    assert body["assessment"]["verdict"] == "SUSPICIOUS"  # the undeclared knife still decides

    # Officer decision after arrival -> DECIDED
    w.db.add(InspectionHistory(id=uuid.uuid4(), shipment_id=w.ship.id, officer_id=uuid.uuid4(),
                               decision="flagged", notes="Hold", decided_at=T0 + timedelta(minutes=200)))
    body = w.client.get(f"/shipments/{w.ship.id}/inspection-report").json()
    assert body["lifecycle_status"] == "DECIDED"
    assert body["decisions"][0]["decision"] == "flagged"


def test_report_unknown_shipment_404(world):
    assert world.client.get(f"/shipments/{uuid.uuid4()}/inspection-report").status_code == 404
