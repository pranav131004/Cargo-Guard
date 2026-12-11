"""
Tests for Model 2 (general cargo items), which runs ALONGSIDE YOLO.

No real weights needed. An optional test runs the real Model 2 weights:
    set CARGO_TEST_WEIGHTS=C:\\CargoGuard_models\\model2_hixray_pretrained\\best.pt
    set CARGO_TEST_IMAGE=C:\\path\\to\\xray.jpg
    python -m pytest tests\\test_cargo_model.py -v
"""
import contextlib
import os
import uuid

import numpy as np
import pytest

from app.core.config import settings
from app.models.models import CargoModelRun, Detection, RiskAssessment, Scan, ShipmentInvoice
from app.schemas.invoice import InvoiceIn
from app.services import cargo_detection_service as cds
from app.services.cargo_run_store import get_cargo_run, save_cargo_run
from app.services.invoice_store import compare_scan_with_invoice
from app.services.item_categories import cargo_class_category
from tests.test_detection_service import _Boxes, _Result, _png_bytes
from tests.test_inspection_stages import FakeSession, _png, _upload, ssim_on, world  # noqa: F401 (fixtures)

HIXRAY_NAMES = {0: "PO1", 1: "PO2", 2: "Tablet", 3: "Mobile Phone", 4: "Laptop",
                5: "Cosmetics", 6: "Water", 7: "Nonmetallic Lighter"}
LDXRAY_NAMES = {0: "Mobile_Phone", 1: "Powerbank", 2: "Laptop", 3: "Tablet",
                4: "Liquid_Container", 5: "Nonmetallic_Lighter"}


class _FakeModel:
    def __init__(self, names, boxes):
        self.names = names
        self._boxes = boxes

    def predict(self, img, **kwargs):
        return [_Result(self._boxes, self.names)]


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    cds.reset_model_cache()
    monkeypatch.setattr(settings, "cargo_model_path", "")
    monkeypatch.setattr(settings, "cargo_model_name", "")
    yield
    cds.reset_model_cache()


def _enable(monkeypatch, names=HIXRAY_NAMES, boxes=None, name="HiXray stand-in"):
    boxes = boxes or _Boxes([[10, 10, 110, 60]], [0.88], [4])
    monkeypatch.setattr(settings, "cargo_model_path", "C:/fake/model2.pt")
    monkeypatch.setattr(settings, "cargo_model_name", name)
    monkeypatch.setattr(cds, "_load_model", lambda: _FakeModel(names, boxes))


def yolo(label, conf, prohibited=True):
    return {"item_label": label, "confidence": conf, "is_prohibited": prohibited,
            "bbox_x": 0.1, "bbox_y": 0.1, "bbox_width": 0.2, "bbox_height": 0.2}


def cargo_det(label, conf, cat):
    return {"item_label": label, "canonical_name": cat, "confidence": conf, "is_prohibited": False,
            "bbox_x": 0.5, "bbox_y": 0.5, "bbox_width": 0.2, "bbox_height": 0.2}


def run(dets, categories=("laptop", "lighter", "phone", "powerbank", "tablet"), status="completed"):
    return {"status": status, "model_name": "HiXray stand-in", "class_names": [],
            "categories": list(categories), "detections": dets, "error": None}


def line(result, item):
    return next(l for l in result.lines if l.item == item)


# ---------- class names -> invoice categories ----------

@pytest.mark.parametrize("name, cat", [
    ("PO1", "powerbank"), ("PO2", "powerbank"), ("Tablet", "tablet"), ("Mobile Phone", "phone"),
    ("Laptop", "laptop"), ("Cosmetics", "cosmetics"), ("Water", "liquid"),
    ("Nonmetallic Lighter", "lighter"), ("Mobile_Phone", "phone"), ("Powerbank", "powerbank"),
    ("Liquid_Container", "liquid"), ("Nonmetallic_Lighter", "lighter"),
])
def test_model2_class_names_map_to_categories(name, cat):
    assert cargo_class_category(name) == cat


def test_both_model2_versions_cover_their_classes():
    assert cds.categories_for(list(LDXRAY_NAMES.values())) == [
        "laptop", "lighter", "liquid", "phone", "powerbank", "tablet"]
    assert "cosmetics" in cds.categories_for(list(HIXRAY_NAMES.values()))


def test_invoice_words_for_new_categories():
    from app.services.item_categories import canonical_category as cc
    assert cc("Power banks 10000mAh") == "powerbank"
    assert cc("Portable charger") == "powerbank"
    assert cc("iPad tablets") == "tablet"
    assert cc("Mineral water bottles") == "liquid"
    assert cc("Cigarette lighters") == "lighter"
    assert cc("Phone chargers") == "electronics"  # a plain charger is not a power bank


# ---------- running Model 2 ----------

def test_model2_off_by_default_returns_none():
    assert cds.is_enabled() is False
    assert cds.run_cargo_detection(_png_bytes()) is None


def test_model2_run_gives_boxes_and_categories(monkeypatch):
    _enable(monkeypatch)
    r = cds.run_cargo_detection(_png_bytes(200, 100))
    assert r["status"] == "completed"
    assert r["model_name"] == "HiXray stand-in"
    assert "laptop" in r["categories"] and "cosmetics" in r["categories"]
    [d] = r["detections"]
    assert d["item_label"] == "Laptop" and d["canonical_name"] == "laptop"
    assert d["is_prohibited"] is False
    assert d["bbox_x"] == 0.05 and d["bbox_width"] == 0.5


def test_missing_weights_fail_softly(monkeypatch):
    monkeypatch.setattr(settings, "cargo_model_path", "C:/does/not/exist.pt")
    r = cds.run_cargo_detection(_png_bytes())
    assert r["status"] == "failed"
    assert "not found" in r["error"]
    assert r["detections"] == []


def test_model2_never_uses_the_yolo_model_cache(monkeypatch):
    from app.services import detection_service as ds
    monkeypatch.setattr(ds, "_load_model", lambda: pytest.fail("Model 2 must not load Model 1"))
    _enable(monkeypatch)
    assert cds.run_cargo_detection(_png_bytes())["status"] == "completed"


# ---------- invoice matching with Model 2 ----------

INVOICE = InvoiceIn(items=[
    {"name": "Laptops", "quantity": 1},
    {"name": "Power banks"},
    {"name": "Cotton T-shirts"},
    {"name": "Kitchen knives"},
])


def test_model2_confirms_lines_yolo_cannot():
    r = compare_scan_with_invoice(
        INVOICE,
        [yolo("Straight_Knife", 0.9)],
        cargo_run=run([cargo_det("Laptop", 0.88, "laptop"), cargo_det("Mobile Phone", 0.81, "phone"),
                       cargo_det("Tablet", 0.3, "tablet")]),
    )
    assert r.detection_sources == ["YOLO", "CARGO_MODEL"]
    assert line(r, "Kitchen knives").reason_code == "DETECTED_BY_YOLO"
    lap = line(r, "Laptops")
    assert lap.status == "MATCHED" and lap.reason_code == "DETECTED_BY_CARGO_MODEL"
    assert "Model 2 (HiXray stand-in)" in lap.reason
    # Model 2 can see power banks but did not: not detected, never "missing"
    pb = line(r, "Power banks")
    assert pb.status == "NEEDS_VERIFICATION" and pb.reason_code == "NOT_DETECTED"
    # No model can see clothes
    assert line(r, "Cotton T-shirts").reason_code == "NO_MODEL_FOR_CATEGORY"
    # A phone not on the invoice is undeclared; the weak tablet is review-only
    assert [u.detected.name for u in r.undeclared] == ["Mobile Phone"]
    assert r.undeclared[0].status == "UNDECLARED"
    assert [d.name for d in r.low_confidence] == ["Tablet"]
    assert any("Model 2 recognises" in n for n in r.notes)


def test_model2_quantity_discrepancy():
    r = compare_scan_with_invoice(
        INVOICE, [],
        cargo_run=run([cargo_det("Laptop", 0.9, "laptop"), {**cargo_det("Laptop", 0.8, "laptop"), "bbox_x": 0.0}]),
    )
    [q] = [d for d in r.discrepancies if d.kind == "quantity"]
    assert q.item == "laptop" and q.observed == 2 and "Model 2" in q.message


def test_without_model2_comparison_is_unchanged():
    before = compare_scan_with_invoice(INVOICE, [yolo("Straight_Knife", 0.9)])
    assert before.detection_sources == ["YOLO"]
    assert line(before, "Laptops").reason_code == "NO_MODEL_FOR_CATEGORY"
    assert any(n.startswith("Phase 1 uses only the YOLO model") for n in before.notes)


def test_failed_model2_run_falls_back_to_yolo_only():
    failed = {**run([]), "status": "failed", "error": "weights not found"}
    r = compare_scan_with_invoice(INVOICE, [yolo("Straight_Knife", 0.9)], cargo_run=failed)
    assert r.detection_sources == ["YOLO"]
    assert line(r, "Laptops").reason_code == "NO_MODEL_FOR_CATEGORY"
    assert any("did not run" in n and "weights not found" in n for n in r.notes)


def test_saved_db_row_works_like_fresh_result():
    row = CargoModelRun(scan_id=uuid.uuid4(), status="completed", model_name="HiXray stand-in",
                        class_names=[], categories=["laptop"], detections=[cargo_det("Laptop", 0.9, "laptop")])
    r = compare_scan_with_invoice(INVOICE, [], cargo_run=row)
    assert line(r, "Laptops").status == "MATCHED"


# ---------- storing runs ----------

class SavepointSession(FakeSession):
    @contextlib.contextmanager
    def begin_nested(self):
        yield


class BrokenSession:
    def begin_nested(self):
        raise RuntimeError('relation "cargo_model_runs" does not exist')


def test_store_and_load_run():
    db = SavepointSession()
    scan_id = uuid.uuid4()
    assert save_cargo_run(db, scan_id, run([cargo_det("Laptop", 0.9, "laptop")])) is True
    assert get_cargo_run(db, scan_id).model_name == "HiXray stand-in"
    assert get_cargo_run(db, uuid.uuid4()) is None


def test_missing_table_never_breaks_anything():
    assert save_cargo_run(BrokenSession(), uuid.uuid4(), run([])) is False
    assert get_cargo_run(BrokenSession(), uuid.uuid4()) is None
    assert save_cargo_run(SavepointSession(), uuid.uuid4(), None) is False


# ---------- full upload with both models ----------

def test_upload_runs_both_models_without_touching_risk(world, monkeypatch):  # noqa: F811
    w = world
    w.db.__class__ = SavepointSession
    w.db.rows.append(ShipmentInvoice(id=uuid.uuid4(), shipment_id=w.ship_a.id, source="manual",
                                     items=[{"name": "Laptop"}]))
    _enable(monkeypatch, boxes=_Boxes([[10, 10, 110, 60], [120, 120, 180, 190]], [0.9, 0.85], [4, 3]))

    r = _upload(w, w.ship_a, _png(), monkeypatch=monkeypatch)
    assert r.status_code == 201
    body = r.json()

    # Model 1 is unchanged: no detections, so the scan is safe
    assert body["detections"] == []
    assert body["verdict"] == "SAFE"
    assert w.db.of(Detection) == []
    risk = w.db.of(RiskAssessment)[0]
    assert float(risk.risk_score) == body["risk_assessment"]["risk_score"]

    # Model 2 ran and was stored on its own
    cargo = body["cargo_detections"]
    assert cargo["status"] == "completed"
    assert [d["item_label"] for d in cargo["detections"]] == ["Laptop", "Mobile Phone"]
    [stored] = w.db.of(CargoModelRun)
    assert stored.scan_id == w.db.of(Scan)[0].id

    inv = body["invoice_comparison"]
    assert inv["detection_sources"] == ["YOLO", "CARGO_MODEL"]
    assert inv["lines"][0]["status"] == "MATCHED"
    assert [u["detected"]["name"] for u in inv["undeclared"]] == ["Mobile Phone"]


def test_upload_with_model2_off_has_no_cargo_section(world, monkeypatch):  # noqa: F811
    r = _upload(world, world.ship_a, _png(), monkeypatch=monkeypatch)
    assert r.status_code == 201
    assert r.json()["cargo_detections"] is None
    assert world.db.of(CargoModelRun) == []


def test_upload_still_succeeds_when_model2_is_broken(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "cargo_model_path", "C:/does/not/exist.pt")
    r = _upload(world, world.ship_a, _png(), monkeypatch=monkeypatch)
    assert r.status_code == 201
    assert r.json()["cargo_detections"]["status"] == "failed"


# ---------- optional: real weights ----------

@pytest.mark.skipif(not os.environ.get("CARGO_TEST_WEIGHTS"), reason="set CARGO_TEST_WEIGHTS to run")
def test_real_model2_weights(monkeypatch):
    monkeypatch.setattr(settings, "cargo_model_path", os.environ["CARGO_TEST_WEIGHTS"])
    image = os.environ.get("CARGO_TEST_IMAGE")
    data = open(image, "rb").read() if image else _png_bytes(640, 640)
    r = cds.run_cargo_detection(data)
    assert r["status"] == "completed", r["error"]
    assert r["categories"], "the weights' classes should map to invoice categories"
    for d in r["detections"]:
        assert 0 <= d["bbox_x"] <= 1 and d["is_prohibited"] is False
