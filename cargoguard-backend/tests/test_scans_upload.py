"""
Route tests for POST /scans/upload error handling.

Uses a tiny app with only the scans router, and stand-ins for the DB session
and logged-in officer, so no database or weights are needed.
"""
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.deps import get_current_officer
from app.database import get_db
from app.routers import scans
from app.services.detection_service import InvalidImageError, ModelNotAvailableError


@pytest.fixture
def client_and_db():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = MagicMock(id=uuid.uuid4())
    app = FastAPI()
    app.include_router(scans.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: MagicMock(id=uuid.uuid4())
    return TestClient(app, raise_server_exceptions=False), db


def _post(client, data=b"fake-image-bytes"):
    return client.post(
        "/scans/upload",
        data={"shipment_id": str(uuid.uuid4())},
        files={"image": ("scan.jpg", data, "image/jpeg")},
    )


def test_detector_receives_image_bytes_not_path(client_and_db, monkeypatch):
    client, _ = client_and_db
    seen = {}

    def fake_detect(arg):
        seen["arg"] = arg
        return []

    def stop_upload(*a, **k):
        raise RuntimeError("stop after detection")

    monkeypatch.setattr(scans, "run_detection", fake_detect)
    monkeypatch.setattr(scans, "upload_file", stop_upload)
    _post(client, b"\x89PNG-bytes")
    assert seen["arg"] == b"\x89PNG-bytes"


def test_missing_model_returns_503_and_saves_nothing(client_and_db, monkeypatch):
    client, db = client_and_db
    upload = MagicMock()

    def no_model(_):
        raise ModelNotAvailableError("YOLO_MODEL_PATH is not set")

    monkeypatch.setattr(scans, "run_detection", no_model)
    monkeypatch.setattr(scans, "upload_file", upload)
    res = _post(client)
    assert res.status_code == 503
    assert "YOLO_MODEL_PATH" in res.json()["detail"]
    upload.assert_not_called()
    db.add.assert_not_called()


def test_bad_image_returns_400(client_and_db, monkeypatch):
    client, db = client_and_db

    def bad(_):
        raise InvalidImageError("Uploaded file is not a readable image")

    monkeypatch.setattr(scans, "run_detection", bad)
    res = _post(client)
    assert res.status_code == 400
    db.add.assert_not_called()
