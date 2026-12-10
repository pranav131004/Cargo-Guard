"""Tests for the SSIM comparison step of the scan upload."""
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import ScanComparison
from app.routers import scans
from app.services import scan_comparison_service as svc


def _png(add_box: bool = False) -> bytes:
    img = np.full((200, 200), 90, dtype=np.uint8)
    cv2.rectangle(img, (20, 20), (80, 80), 160, -1)
    if add_box:
        cv2.rectangle(img, (120, 120), (170, 170), 250, -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


@pytest.fixture
def stored(monkeypatch):
    saved = {}

    def fake_upload(data, name, content_type="image/png"):
        saved[name] = data
        return f"xray-scans/{name}"

    monkeypatch.setattr(svc, "upload_file", fake_upload)
    monkeypatch.setattr(settings, "ssim_enabled", True)
    return saved


def _scan():
    return SimpleNamespace(id=uuid.uuid4(), shipment_id=uuid.uuid4())


def _db(previous=None):
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.first.return_value = previous
    return db


def test_uploaded_reference_finds_added_object(stored):
    db = _db()
    out = svc.run_scan_comparison(db, _scan(), _png(add_box=True), reference_bytes=_png())
    assert out.status == "success"
    assert out.reference_source == "uploaded"
    assert out.ssim_score < 1.0
    assert out.changed_region_count >= 1
    region = out.difference_regions[0]
    assert 100 <= region.x <= 175 and 100 <= region.y <= 175
    assert out.highlighted_image_path.startswith("xray-scans/ssim_")
    assert len(stored) == 2  # highlighted image + diff map
    row = db.add.call_args[0][0]
    assert isinstance(row, ScanComparison) and row.status == "success"


def test_identical_images_have_no_changes(stored):
    out = svc.run_scan_comparison(_db(), _scan(), _png(), reference_bytes=_png())
    assert out.ssim_score == pytest.approx(1.0)
    assert out.changed_region_count == 0


def test_uses_earlier_scan_of_same_shipment(stored, monkeypatch):
    previous = SimpleNamespace(id=uuid.uuid4(), image_path="xray-scans/old.png")
    monkeypatch.setattr(svc, "download_file", lambda path: _png() if path == "xray-scans/old.png" else None)
    out = svc.run_scan_comparison(_db(previous), _scan(), _png(add_box=True))
    assert out.status == "success"
    assert out.reference_source == "previous_scan"
    assert out.reference_scan_id == previous.id


def test_skipped_when_no_reference(stored):
    db = _db(previous=None)
    out = svc.run_scan_comparison(db, _scan(), _png())
    assert out.status == "skipped"
    assert "No earlier scan" in out.message
    db.add.assert_not_called()


def test_bad_reference_is_recorded_as_failed_not_raised(stored):
    db = _db()
    out = svc.run_scan_comparison(db, _scan(), _png(), reference_bytes=b"not an image")
    assert out.status == "failed"
    assert out.message
    db.add.assert_called_once()


def test_download_error_is_recorded_as_failed(stored, monkeypatch):
    previous = SimpleNamespace(id=uuid.uuid4(), image_path="xray-scans/gone.png")

    def boom(path):
        raise FileNotFoundError("gone")

    monkeypatch.setattr(svc, "download_file", boom)
    out = svc.run_scan_comparison(_db(previous), _scan(), _png())
    assert out.status == "failed"
    assert "gone" in out.message


def test_disabled_returns_none(monkeypatch):
    monkeypatch.setattr(settings, "ssim_enabled", False)
    db = _db()
    assert svc.run_scan_comparison(db, _scan(), _png(), reference_bytes=_png()) is None
    db.add.assert_not_called()


# ---- upload route -------------------------------------------------------

@pytest.fixture
def client():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = MagicMock(id=uuid.uuid4())
    app = FastAPI()
    app.include_router(scans.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: MagicMock(id=uuid.uuid4())
    return TestClient(app, raise_server_exceptions=False)


def test_empty_reference_image_returns_400(client, monkeypatch):
    monkeypatch.setattr(scans, "run_detection", lambda b: [])
    r = client.post(
        "/scans/upload",
        data={"shipment_id": str(uuid.uuid4())},
        files={"image": ("scan.png", _png(), "image/png"), "reference_image": ("ref.png", b"", "image/png")},
    )
    assert r.status_code == 400


def test_route_passes_reference_bytes_to_ssim(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(scans, "run_detection", lambda b: [])
    monkeypatch.setattr(scans, "upload_file", lambda *a, **k: "xray-scans/x.png")

    def fake_compare(db, scan, current, reference):
        seen["current"], seen["reference"] = current, reference
        raise RuntimeError("stop after ssim")

    monkeypatch.setattr(scans, "run_scan_comparison", fake_compare)
    client.post(
        "/scans/upload",
        data={"shipment_id": str(uuid.uuid4())},
        files={"image": ("scan.png", b"current", "image/png"), "reference_image": ("ref.png", b"ref", "image/png")},
    )
    assert seen == {"current": b"current", "reference": b"ref"}


# ---- ssim_service local change signals ----------------------------------

def test_ssim_service_identical_local_signals(tmp_path):
    from app.services.ssim_service import compare_xray_images

    img = np.full((240, 320), 180, dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (140, 140), 90, -1)
    p1 = tmp_path / "ref.png"
    p2 = tmp_path / "same.png"
    cv2.imwrite(str(p1), img)
    cv2.imwrite(str(p2), img)

    out = compare_xray_images(p1, p2, output_dir=tmp_path / "out")
    assert out["comparison_status"] == "success"
    assert out["ssim_score"] == pytest.approx(1.0)
    assert out["similarity_percentage"] == pytest.approx(100.0)
    assert out["min_local_ssim"] == pytest.approx(1.0)
    assert out["largest_region_area_ratio"] == 0.0
    assert out["changed_region_count"] == 0


def test_ssim_service_small_object_flags_local_signals(tmp_path):
    from app.services.ssim_service import compare_xray_images

    base = np.full((500, 500), 210, dtype=np.uint8)
    cv2.rectangle(base, (40, 40), (220, 220), 140, -1)
    added = base.copy()
    # Small blade-like addition covering <1% of total pixels
    cv2.rectangle(added, (320, 300), (360, 316), 35, -1)

    p1 = tmp_path / "ref.png"
    p2 = tmp_path / "added.png"
    cv2.imwrite(str(p1), base)
    cv2.imwrite(str(p2), added)

    out = compare_xray_images(p1, p2, output_dir=tmp_path / "out")
    assert out["comparison_status"] == "success"
    # Global similarity remains above 90%, yet local signals catch the change
    assert out["similarity_percentage"] > 90.0
    assert out["changed_region_count"] >= 1
    assert out["min_local_ssim"] < 0.5
    assert 0.0 < out["largest_region_area_ratio"] < 0.05
    expected_ratio = round(out["difference_regions"][0]["area"] / (500 * 500), 6)
    assert out["largest_region_area_ratio"] == pytest.approx(expected_ratio)


def test_ssim_service_failed_returns_none_local_signals(tmp_path):
    from app.services.ssim_service import compare_xray_images

    out = compare_xray_images(
        tmp_path / "missing_a.png",
        tmp_path / "missing_b.png",
        output_dir=tmp_path / "out",
    )
    assert out["comparison_status"] == "failed"
    assert out["ssim_score"] is None
    assert out["min_local_ssim"] is None
    assert out["largest_region_area_ratio"] is None
    assert out["error_message"]
