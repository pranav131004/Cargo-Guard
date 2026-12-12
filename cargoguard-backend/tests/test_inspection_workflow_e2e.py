"""
The complete inspection workflow through the REAL API on a REAL database
session (in-memory SQLite), exactly as the redesigned frontend drives it:

  register container -> register ESP32 -> register shipment -> assign
  -> invoice (once) -> origin X-ray (BASELINE) -> ESP32 readings in transit
  -> destination X-ray (DESTINATION) -> combined report -> officer decision
  -> history / cases / containers / dashboard

Only the AI model calls are replaced (YOLO Model 1, Model 2, invoice
OCR + Gemini): no weights or Gemini key in tests. Everything else is real:
routers, schemas, storage (local temp dir), SSIM (OpenCV/scikit-image on two
generated images), sensor ingestion and event detection, the lifecycle risk
rules, cases and dashboard.

Set CG_DUMP_FIXTURES=<file> to save the real responses as JSON; the frontend
browser tests use them so both sides share one contract.
"""
import json
import os
import time
import uuid
from types import SimpleNamespace

import cv2
import numpy as np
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
from app.models.models import Officer
from app.routers import containers, dashboard, history, lifecycle, scans, sensors, shipments
from app.services.cargo_detection_service import STATUS_COMPLETED, categories_for
from app.services.item_categories import cargo_class_category

KEY = "e2e-device-key"
G = 9.80665
MODEL2_CLASSES = ["Mobile_Phone", "Powerbank", "Laptop", "Tablet", "Liquid_Container", "Nonmetallic_Lighter"]


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kw):  # test-only: SQLite has no JSONB
    return "JSON"


def _xray(with_knife: bool) -> bytes:
    """Synthetic grey 'X-ray': boxes; the destination one has an extra object."""
    img = np.full((240, 320), 200, np.uint8)
    cv2.rectangle(img, (40, 60), (140, 160), 90, -1)      # laptop-like block
    cv2.rectangle(img, (180, 70), (230, 150), 120, -1)
    if with_knife:
        cv2.line(img, (250, 40), (300, 200), 30, 6)       # new elongated object
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


ORIGIN, DESTINATION = _xray(False), _xray(True)


def _det(label, conf, prohibited, x=10):
    return {"item_label": label, "confidence": conf, "bbox_x": x, "bbox_y": 20,
            "bbox_width": 60, "bbox_height": 40, "is_prohibited": prohibited}


def fake_model1(image_bytes):
    # Origin: nothing prohibited. Destination: a folding knife appeared.
    return [_det("Folding_Knife", 0.91, True, x=250)] if image_bytes == DESTINATION else []


def fake_model2(image_bytes):
    det = {**_det("Laptop", 0.88, False), "canonical_name": cargo_class_category("Laptop")}
    return {"status": STATUS_COMPLETED, "model_name": "LDXray YOLOv8 (test stand-in)",
            "class_names": MODEL2_CLASSES, "categories": categories_for(MODEL2_CLASSES),
            "detections": [det], "error": None}


def fake_invoice_ai(data, ext):
    return {"success": True, "source_file": f"invoice{ext}", "ocr_text": "INVOICE INV-77 ...",
            "ocr_quality": "good", "ocr_warnings": [],
            "invoice_data": {"invoice_number": "INV-77", "invoice_date": "2026-12-01",
                             "items": [{"item_name": "Laptop", "quantity": 1},
                                       {"item_name": "Mobile Phone", "quantity": 2}]},
            "validation": {"is_valid": True}}


@pytest.fixture
def api(monkeypatch, tmp_path):
    for name, value in {
        "device_api_key": KEY,
        "upload_dir": str(tmp_path / "uploads"),
        "supabase_url": "",
        "ssim_enabled": True,
        "sensor_events_auto_process": True,
        "sensor_imu_min_consecutive": 3,
        "device_online_seconds": 60,
        "device_offline_seconds": 300,
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(scans, "run_detection", fake_model1)
    monkeypatch.setattr(scans, "run_cargo_detection", fake_model2)
    monkeypatch.setattr(shipments, "run_invoice_ai", fake_invoice_ai)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False)()
    officer = Officer(id=uuid.uuid4(), full_name="Officer E2E", email="e2e@example.com", password_hash="x")
    db.add(officer)
    db.commit()

    app = FastAPI()
    for r in (containers, dashboard, history, lifecycle, scans, sensors, shipments):
        app.include_router(r.router)
    app.include_router(lifecycle.events_router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: officer
    yield SimpleNamespace(client=TestClient(app), db=db)
    db.close()
    engine.dispose()


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def test_complete_inspection_workflow(api):
    c = api.client
    dump = {}

    def case_of(shipment_id):
        return next(x for x in ok(c.get("/inspections/cases")) if x["shipment_id"] == shipment_id)

    def container_row(cid):
        return next(x for x in ok(c.get("/containers?include_status=true")) if x["id"] == cid)

    # 1. Container received and registered, ESP32 linked
    container = ok(c.post("/containers", json={"container_number": "CG-CON-900", "monitoring_mode": "real"}), 201)
    cid = container["id"]
    ok(c.post("/containers/devices", json={"device_id": "ESP32-E2E", "container_id": cid}), 201)
    row = container_row(cid)
    assert row["live"]["device_status"] == "OFFLINE"          # registered, never seen: not shown as live
    assert row["live"]["sensor_data_status"] == "NO_DATA"
    assert row["live"]["active_shipment"] is None
    dump["container_registered"] = row

    # 2. Inspection case = shipment, assigned to the container
    shipment = ok(c.post("/shipments", json={"shipment_ref": "SHP-E2E-1", "declared_contents": "laptops and phones"}), 201)
    sid = shipment["id"]
    ok(c.post(f"/containers/{cid}/assign", json={"shipment_id": sid}), 201)
    row = container_row(cid)
    assert row["live"]["active_shipment"]["id"] == sid        # found automatically from the container
    assert row["live"]["inspection_stage"] == "INVOICE_PENDING"
    assert case_of(sid)["stage"] == "INVOICE_PENDING"

    # 3. Invoice uploaded once (OCR + Gemini stand-in), saved for every scan
    inv = ok(c.post(f"/shipments/{sid}/invoice/upload",
                    files={"file": ("invoice.pdf", b"%PDF-1.4 test", "application/pdf")}))
    assert [i["item_name"] for i in inv["invoice"]["items"]] == ["Laptop", "Mobile Phone"]
    assert case_of(sid)["stage"] == "REFERENCE_SCAN_PENDING"
    dump["invoice_upload"] = inv

    # 4. Origin X-ray as BASELINE_INSPECTION for this container
    base = ok(c.post("/scans/upload",
                     data={"shipment_id": sid, "inspection_stage": "BASELINE_INSPECTION", "container_id": cid},
                     files={"image": ("origin.png", ORIGIN, "image/png")}), 201)
    assert base["scan"]["inspection_stage"] == "BASELINE_INSPECTION"
    assert base["detections"] == []                           # Model 1: nothing prohibited
    assert base["cargo_detections"]["detections"][0]["item_label"] == "Laptop"   # Model 2 separate
    assert base["verdict"] == "SAFE"
    assert base["invoice_comparison"] is not None              # invoice reused automatically
    assert case_of(sid)["stage"] == "FINAL_SCAN_PENDING"
    dump["baseline_result"] = base

    # 5. ESP32 readings during transport (firmware payload), one with the door open
    for door in ("CLOSED", "OPEN", "CLOSED"):
        ok(c.post("/sensors/device-readings", headers={"X-Device-Key": KEY}, json={
            "device_id": "ESP32-E2E", "temperature": 28.3, "humidity": 63.2,
            "ax": 0.1, "ay": 0.0, "az": G, "gx": 0.1, "gy": 0.0, "gz": 0.0,
            "door_status": door, "gps_valid": False, "latitude": None, "longitude": None}), 201)
    row = container_row(cid)
    assert row["live"]["device_status"] == "ONLINE"
    assert row["live"]["sensor_data_status"] == "AVAILABLE"
    assert row["live"]["door_status"] == "CLOSED"
    assert case_of(sid)["stage"] == "IN_TRANSIT"
    twin = ok(c.get(f"/containers/{cid}/digital-twin"))
    assert any(e["event_type"] == "DOOR_OPEN" for e in twin["recent_events"])
    dump["container_in_transit"] = row
    dump["digital_twin"] = twin
    dump["readings"] = ok(c.get(f"/sensors/containers/{cid}/readings?limit=100"))

    time.sleep(1.1)  # SQLite stores upload times to the second: keep readings inside the window

    # 6. Destination X-ray: both models again, compared with the origin X-ray
    dest = ok(c.post("/scans/upload",
                     data={"shipment_id": sid, "inspection_stage": "DESTINATION_INSPECTION", "container_id": cid},
                     files={"image": ("destination.png", DESTINATION, "image/png")}), 201)
    assert dest["detections"][0]["item_label"] == "Folding_Knife"
    assert dest["verdict"] == "SUSPICIOUS"
    assert dest["ssim_comparison"]["status"] == "success"      # real SSIM against the origin X-ray
    assert dest["ssim_comparison"]["reference_scan_id"] == base["scan"]["id"]
    assert 0 < dest["ssim_comparison"]["ssim_score"] < 1
    dump["destination_result"] = dest

    # 7. Combined report: both scans, difference, invoice, SSIM, transit events
    report = ok(c.get(f"/shipments/{sid}/inspection-report"))
    assert report["baseline"]["scan"]["id"] == base["scan"]["id"]
    assert report["destination"]["scan"]["id"] == dest["scan"]["id"]
    assert report["container"]["container_number"] == "CG-CON-900"
    diff = {r["item_label"]: r["status"] for r in report["detection_diff"]["rows"]}
    assert diff.get("Folding_Knife") == "NEWLY_DETECTED"
    assert report["sensors"]["reading_count"] == 3
    transit = [e for e in report["sensors"]["events"] if e["in_transit_window"]]
    assert any(e["event_type"] == "DOOR_OPEN" for e in transit)
    assert report["assessment"]["verdict"] == "SUSPICIOUS"
    assert report["assessment"]["assessment_stage"] == "COMPLETE"
    case = case_of(sid)
    assert case["stage"] == "MANUAL_REVIEW_REQUIRED"
    assert case["verdict"] == report["assessment"]["verdict"]
    dump["report_before_decision"] = report

    # stored per-scan results (no AI re-run): both models + Shapley explanation
    for scan_id in (base["scan"]["id"], dest["scan"]["id"]):
        stored = ok(c.get(f"/scans/{scan_id}/results"))
        assert stored["cargo_detections"]["status"] == "completed"
        assert stored["explanation"] is not None
        dump[f"scan_results_{scan_id}"] = stored

    # 8. Officer decision -> completed, in history and on the dashboard
    ok(c.post("/inspections", json={"shipment_id": sid, "decision": "manual_inspection",
                                     "notes": "Knife found at destination; door opened in transit"}), 201)
    assert case_of(sid)["stage"] == "COMPLETED"
    hist = ok(c.get("/history"))
    assert hist[0]["shipment_id"] == sid
    summary = ok(c.get("/dashboard/summary"))
    assert summary["containers_total"] == 1
    assert summary["devices"]["ONLINE"] == 1
    assert summary["inspection_stages"]["COMPLETED"] == 1
    assert summary["verdicts"]["SUSPICIOUS"] == 1
    assert any(e["event_type"] == "DOOR_OPEN" for e in summary["recent_events"])

    dump.update({
        "report": ok(c.get(f"/shipments/{sid}/inspection-report")),
        "cases": ok(c.get("/inspections/cases")),
        "containers": ok(c.get("/containers?include_status=true")),
        "dashboard": summary,
        "history": hist,
        "shipments": ok(c.get("/shipments")),
        "devices": ok(c.get("/containers/devices")),
        "container": ok(c.get(f"/containers/{cid}")),
    })
    path = os.environ.get("CG_DUMP_FIXTURES")
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dump, f, indent=1, default=str)


def test_scan_without_stage_is_not_part_of_the_assessment(api):
    """Why the new Analyze page always sends the stage: an unstaged scan is
    stored but never counted as origin or destination in the report."""
    c = api.client
    sid = ok(c.post("/shipments", json={"shipment_ref": "SHP-NOSTAGE"}), 201)["id"]
    ok(c.post("/scans/upload", data={"shipment_id": sid}, files={"image": ("x.png", ORIGIN, "image/png")}), 201)
    report = ok(c.get(f"/shipments/{sid}/inspection-report"))
    assert report["baseline"] is None and report["destination"] is None
    case = next(x for x in ok(c.get("/inspections/cases")) if x["shipment_id"] == sid)
    assert case["stage"] == "INVOICE_PENDING"
