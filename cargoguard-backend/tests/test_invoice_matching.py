"""
Invoice vs X-ray comparison (Phase 1: YOLO only).

UNIT TESTS WITH MOCK DETECTIONS: cases 1-12 below build detections by hand.
No model is loaded. Cases 2, 5 and 7 use hand-made zero-shot (OWLv2 / CLIP)
items only to prove the merge structure is ready; no zero-shot model is
installed or called in Phase 1.

REAL-INFERENCE TEST: test_real_yolo_with_invoice at the end runs the real
YOLO weights and is skipped unless YOLO_TEST_WEIGHTS (and optionally
YOLO_TEST_IMAGE) is set.
"""
import os
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Detection, Scan, Shipment, ShipmentInvoice
from app.routers import scans, shipments
from app.schemas.invoice import InvoiceIn
from app.services.detection_merge import merge_detections, yolo_to_items, zero_shot_item
from app.services.invoice_matching_service import compare_invoice
from app.services.risk_engine import assess_risk, decide_verdict

THRESHOLD = 0.5      # YOLO invoice-matching threshold used in the unit tests
CLIP_MIN = 0.25      # made-up zero-shot threshold for the mock items


def yolo(label, conf, x=0.1, y=0.1, w=0.2, h=0.2):
    return {"item_label": label, "confidence": conf, "bbox_x": x, "bbox_y": y,
            "bbox_width": w, "bbox_height": h, "is_prohibited": True}


def run(items, dets=(), zero_shot=(), sources=("YOLO",), declared_weight=None):
    invoice = InvoiceIn(items=items)
    merged = merge_detections(yolo_to_items(dets, THRESHOLD), list(zero_shot))
    return compare_invoice(invoice, merged, list(sources), declared_weight)


def line(result, name):
    return next(l for l in result.lines if l.item == name)


def no_missing_words(result):
    text = str(result.model_dump()).lower()
    assert "'missing'" not in text and "status': 'missing" not in text


# ---------------------------------------------------------------- 1
def test_01_invoice_item_matched_with_yolo():
    r = run([{"name": "Folding Knife", "quantity": 1}], [yolo("Folding_Knife", 0.91)])
    l = line(r, "Folding Knife")
    assert l.status == "MATCHED" and l.reason_code == "DETECTED_BY_YOLO"
    assert l.seen_count == 1 and l.evidence[0].source == "YOLO"
    assert l.evidence[0].confidence == 0.91 and l.evidence[0].similarity is None
    assert r.undeclared == [] and r.discrepancies == []


# ---------------------------------------------------------------- 2 (mock CLIP)
def test_02_invoice_item_matched_with_clip_is_only_possible_match():
    box = {"x": 0.3, "y": 0.3, "width": 0.3, "height": 0.2}
    owl = zero_shot_item("laptop", 0.34, CLIP_MIN, source="OPEN_VOCAB", bbox=box)
    r = run([{"name": "Laptop", "quantity": 1}], zero_shot=[owl], sources=("YOLO", "OPEN_VOCAB"))
    l = line(r, "Laptop")
    # An experimental model can never give MATCHED, only POSSIBLE_MATCH
    assert l.status == "POSSIBLE_MATCH"
    assert l.reason_code == "DETECTED_BY_EXPERIMENTAL_MODEL"
    assert l.evidence[0].similarity == 0.34 and l.evidence[0].confidence is None
    assert l.evidence[0].validation_status == "experimental"

    # A whole-image CLIP scene score is a hint only, never a detection
    scene = zero_shot_item("laptop", 0.9, CLIP_MIN, source="CLIP_SCENE", bbox=box)
    r2 = run([{"name": "Laptop"}], zero_shot=[scene], sources=("YOLO", "CLIP_SCENE"))
    assert line(r2, "Laptop").status == "NEEDS_VERIFICATION"
    assert scene.bbox is None
    assert any("Scene hint" in n for n in r2.notes)


# ---------------------------------------------------------------- 3
def test_03_prohibited_detected_but_not_declared():
    r = run([{"name": "Laptop"}, {"name": "Clothes"}], [yolo("Folding_Knife", 0.88)])
    assert len(r.undeclared) == 1
    u = r.undeclared[0]
    assert u.status == "UNDECLARED" and u.detected.name == "Folding_Knife"
    assert u.detected.is_prohibited is True
    assert r.summary.undeclared == 1
    assert line(r, "Laptop").status == "NEEDS_VERIFICATION"


# ---------------------------------------------------------------- 4
def test_04_declared_but_not_detected_is_needs_verification_not_missing():
    r = run([{"name": "Scissors", "quantity": 2}, {"name": "Mobile Phone", "quantity": 3}])
    sc, ph = line(r, "Scissors"), line(r, "Mobile Phone")
    assert sc.status == "NEEDS_VERIFICATION" and sc.reason_code == "NOT_DETECTED"
    assert "does not mean it is missing" in sc.reason
    assert ph.status == "NEEDS_VERIFICATION" and ph.reason_code == "NO_MODEL_FOR_CATEGORY"
    # fewer seen than declared is never a quantity discrepancy
    assert r.discrepancies == [] and r.undeclared == []
    no_missing_words(r)


# ---------------------------------------------------------------- 5 (mock CLIP)
def test_05_same_object_from_yolo_and_clip_counted_once():
    y = yolo("Utility_Knife", 0.8, 0.20, 0.20, 0.30, 0.20)
    same = zero_shot_item("knife", 0.31, CLIP_MIN, source="OPEN_VOCAB",
                          bbox={"x": 0.21, "y": 0.21, "width": 0.30, "height": 0.20})
    elsewhere = zero_shot_item("knife", 0.30, CLIP_MIN, source="OPEN_VOCAB",
                               bbox={"x": 0.70, "y": 0.70, "width": 0.10, "height": 0.10})
    merged = merge_detections(yolo_to_items([y], THRESHOLD), [same, elsewhere])
    assert len(merged) == 2
    kept = merged[0]
    assert kept.source == "YOLO"
    assert kept.corroborated_by[0]["source"] == "OPEN_VOCAB"
    # scores stay in their own fields, never mixed
    assert kept.confidence == 0.8 and kept.similarity is None
    assert kept.corroborated_by[0]["similarity"] == 0.31

    r = run([{"name": "Knife", "quantity": 1}], [y], zero_shot=[same],
            sources=("YOLO", "OPEN_VOCAB"))
    assert line(r, "Knife").status == "MATCHED" and line(r, "Knife").seen_count == 1
    assert r.discrepancies == []


# ---------------------------------------------------------------- 6
def test_06_low_confidence_yolo_is_review_only():
    r = run([{"name": "Scissors"}], [yolo("Scissor", 0.30), yolo("Straight_Knife", 0.35)])
    assert line(r, "Scissors").reason_code == "ONLY_LOW_CONFIDENCE_DETECTION"
    assert line(r, "Scissors").status == "NEEDS_VERIFICATION"
    assert r.undeclared == []          # low-confidence knife is NOT called undeclared
    assert {d.name for d in r.low_confidence} == {"Scissor", "Straight_Knife"}
    assert all(not d.above_threshold for d in r.low_confidence)


# ---------------------------------------------------------------- 7 (mock CLIP)
def test_07_low_similarity_clip_is_ignored_for_matching():
    weak = zero_shot_item("laptop", 0.12, CLIP_MIN, source="OPEN_VOCAB",
                          bbox={"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2})
    weak_extra = zero_shot_item("machine parts", 0.10, CLIP_MIN, source="OPEN_VOCAB",
                                bbox={"x": 0.5, "y": 0.5, "width": 0.2, "height": 0.2})
    r = run([{"name": "Laptop"}], zero_shot=[weak, weak_extra], sources=("YOLO", "OPEN_VOCAB"))
    assert weak.above_threshold is False
    assert line(r, "Laptop").status == "NEEDS_VERIFICATION"
    assert r.undeclared == []          # no POSSIBLE_UNDECLARED from a weak score
    assert len(r.low_confidence) == 2


# ---------------------------------------------------------------- 8
def test_08_empty_invoice():
    r = run([], [yolo("Folding_Knife", 0.9)])
    assert r.lines == []
    assert [u.status for u in r.undeclared] == ["UNDECLARED"]
    assert any("no items" in n for n in r.notes)

    r2 = run([], [])
    assert r2.status == "success" and r2.lines == [] and r2.undeclared == []


# ---------------------------------------------------------------- 9
def test_09_invalid_invoice_json_rejected():
    with pytest.raises(ValidationError):
        InvoiceIn(items=[{"quantity": 2}])                 # no name / description
    with pytest.raises(ValidationError):
        InvoiceIn(items=[{"name": "Laptop", "quantity": -1}])
    with pytest.raises(ValidationError):
        InvoiceIn(items="not a list")
    with pytest.raises(ValidationError):
        InvoiceIn(items=[], source="email")

    client, _ = _api()
    sid = str(_SHIPMENT.id)
    bad_json = client.put(f"/shipments/{sid}/invoice", content=b"{not json",
                          headers={"Content-Type": "application/json"})
    assert bad_json.status_code == 422
    no_name = client.put(f"/shipments/{sid}/invoice", json={"items": [{"quantity": 1}]})
    assert no_name.status_code == 422


# ---------------------------------------------------------------- 10
def test_10_multiple_invoice_items():
    items = [
        {"name": "Kitchen knife", "quantity": 1, "weight": 0.5, "weight_unit": "kg"},
        {"name": "Scissors", "quantity": 3, "weight": 600, "weight_unit": "g"},
        {"name": "Laptop", "quantity": 2, "weight": 4},
        {"name": "Clothes", "quantity": 10, "weight": 5},
    ]
    dets = [yolo("Folding_Knife", 0.9), yolo("Straight_Knife", 0.8, 0.5, 0.5),
            yolo("Scissor", 0.7, 0.3, 0.6)]
    r = run(items, dets, declared_weight=20)
    assert line(r, "Kitchen knife").status == "MATCHED"
    assert line(r, "Kitchen knife").seen_count == 2
    assert line(r, "Scissors").status == "MATCHED"
    assert line(r, "Laptop").status == "NEEDS_VERIFICATION"
    assert line(r, "Clothes").status == "NEEDS_VERIFICATION"
    kinds = {(d.kind, d.item) for d in r.discrepancies}
    assert ("quantity", "knife") in kinds            # 1 declared, at least 2 seen
    assert ("quantity", "scissors") not in kinds     # 3 declared, 1 seen: not a discrepancy
    w = next(d for d in r.discrepancies if d.kind == "weight")
    assert w.observed == 10.1 and w.declared == 20   # documents only
    assert r.summary.matched == 2 and r.summary.needs_verification == 2


# ---------------------------------------------------------------- 11
def test_11_unknown_item_category():
    r = run([{"name": "Widget assembly XZ-9", "quantity": 4}])
    l = line(r, "Widget assembly XZ-9")
    assert l.status == "NEEDS_VERIFICATION" and l.reason_code == "UNKNOWN_CATEGORY"
    assert l.canonical_name is None


# ---------------------------------------------------------------- 12
def test_12_image_with_no_supported_detections():
    r = run([{"name": "Laptop"}, {"name": "Mobile Phone"}, {"name": "Clothes"},
             {"name": "Machinery parts"}], [])
    assert all(l.status == "NEEDS_VERIFICATION" for l in r.lines)
    assert {l.reason_code for l in r.lines} == {"NO_MODEL_FOR_CATEGORY"}
    assert r.undeclared == [] and r.discrepancies == []
    assert any("no detections" in n for n in r.notes)
    no_missing_words(r)


# ================================================================ API
_SHIPMENT = Shipment(id=uuid.uuid4(), shipment_ref="SHP-1", declared_category="Electronics",
                     declared_weight_kg=12)


class _Q:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k):
        return self

    def order_by(self, *a, **k):
        return self

    def first(self):
        return self.rows[0] if self.rows else None

    def all(self):
        return list(self.rows)


class FakeDB:
    """One shipment, its invoice, one scan and its detections."""

    def __init__(self):
        self.rows = {Shipment: [_SHIPMENT], ShipmentInvoice: [], Scan: [], Detection: []}

    def query(self, model):
        return _Q(self.rows.get(model, []))

    def add(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self.rows.setdefault(type(obj), []).append(obj)

    def commit(self):
        pass

    def refresh(self, obj):
        now = datetime.now(timezone.utc)
        obj.created_at = obj.created_at or now
        obj.updated_at = now


def _api():
    db = FakeDB()
    app = FastAPI()
    app.include_router(shipments.router)
    app.include_router(scans.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: MagicMock(id=uuid.uuid4())
    return TestClient(app), db


GAYATRI_INVOICE = {
    "invoice_number": "INV-2026-0042",
    "invoice_date": "2026-12-01",
    "items": [
        {"description": "Laptop", "quantity": 2, "weight": 4.2, "unit": "kg"},
        {"description": "Folding knife", "quantity": 1},
        {"description": "Cotton T-shirts", "quantity": 20},
    ],
}


def test_api_put_and_get_invoice_with_description_format():
    client, db = _api()
    sid = str(_SHIPMENT.id)
    assert client.get(f"/shipments/{sid}/invoice").status_code == 404

    res = client.put(f"/shipments/{sid}/invoice", json=GAYATRI_INVOICE)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["invoice_number"] == "INV-2026-0042" and len(body["items"]) == 3

    # replacing keeps one invoice per shipment
    client.put(f"/shipments/{sid}/invoice", json={"items": [{"name": "Laptop"}], "source": "ocr"})
    assert len(db.rows[ShipmentInvoice]) == 1
    got = client.get(f"/shipments/{sid}/invoice").json()
    assert got["source"] == "ocr" and got["items"] == [{"name": "Laptop"}]


def test_api_scan_comparison_endpoint_and_verdict_unchanged():
    client, db = _api()
    scan = Scan(id=uuid.uuid4(), shipment_id=_SHIPMENT.id, image_path="x.jpg", status="completed")
    db.rows[Scan].append(scan)

    no_inv = client.get(f"/scans/{scan.id}/comparison").json()
    assert no_inv["status"] == "no_invoice"

    raw = [yolo("Folding_Knife", 0.93), yolo("Scissor", 0.62, 0.5, 0.5)]
    db.rows[Detection] = [Detection(id=uuid.uuid4(), scan_id=scan.id, **d) for d in raw]
    client.put(f"/shipments/{_SHIPMENT.id}/invoice", json=GAYATRI_INVOICE)

    res = client.get(f"/scans/{scan.id}/comparison")
    assert res.status_code == 200, res.text
    c = res.json()
    status = {l["item"]: l["status"] for l in c["lines"]}
    assert status == {"Laptop": "NEEDS_VERIFICATION", "Folding knife": "MATCHED",
                      "Cotton T-shirts": "NEEDS_VERIFICATION"}
    assert [u["detected"]["name"] for u in c["undeclared"]] == ["Scissor"]
    assert c["detection_sources"] == ["YOLO"]

    # The risk engine and verdict see the same detections and give the
    # same answer whether or not an invoice exists.
    level, *_ = assess_risk(raw, _SHIPMENT.declared_category, _SHIPMENT.declared_weight_kg)
    assert decide_verdict(raw, level, settings.verdict_suspicious_confidence)[0] == "SUSPICIOUS"


# ================================================================ REAL INFERENCE
@pytest.mark.skipif(not os.environ.get("YOLO_TEST_WEIGHTS"),
                    reason="set YOLO_TEST_WEIGHTS (and YOLO_TEST_IMAGE) to run real YOLO")
def test_real_yolo_with_invoice(monkeypatch):
    from app.services import detection_service as ds
    monkeypatch.setattr(settings, "yolo_model_path", os.environ["YOLO_TEST_WEIGHTS"])
    ds.reset_model_cache()
    data = open(os.environ["YOLO_TEST_IMAGE"], "rb").read() if os.environ.get("YOLO_TEST_IMAGE") else None
    if data is None:
        pytest.skip("YOLO_TEST_IMAGE not set")
    dets = ds.run_detection(data)
    r = compare_invoice(InvoiceIn(items=[{"name": "Laptop"}, {"name": "Scissors"}]),
                        merge_detections(yolo_to_items(dets, THRESHOLD)), ["YOLO"])
    print("\n", r.summary.text)
    assert line(r, "Laptop").status == "NEEDS_VERIFICATION"
