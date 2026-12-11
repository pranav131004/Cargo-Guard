"""
The scan-failure handling, checked against a REAL SQLAlchemy Session
(in-memory SQLite), not a fake one.

A real Session expires objects after a failed flush/commit and after a
rollback, which the FakeSession tests cannot show. These tests prove that
upload_scan still marks the scan "failed" in the database, keeps the X-ray,
rolls back the results and answers 500, and that a successful upload is
unchanged.

SQLite has no JSONB type, so JSONB columns are created as JSON for these
tests only (the app itself is unchanged and still uses PostgreSQL).
"""
import uuid
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import Base, get_db
from app.models.models import (
    CargoModelRun,
    Detection,
    RiskAssessment,
    Scan,
    ScanComparison,
    Shipment,
)
from app.routers import scans as scans_router
from app.services import scan_comparison_service as svc
from tests.test_inspection_stages import KNIFE, _png

SAVE_ERROR = "Could not save the scan results to the database."


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kw):  # test-only: SQLite has no JSONB
    return "JSON"


MODEL2_RUN = {
    "status": "completed", "model_name": "LDXray YOLOv8", "class_names": ["Laptop"],
    "categories": ["laptop"], "error": None,
    "detections": [{"item_label": "Laptop", "canonical_name": "laptop", "confidence": 0.9,
                    "bbox_x": 0.1, "bbox_y": 0.1, "bbox_width": 0.3, "bbox_height": 0.2,
                    "is_prohibited": False}],
}


@pytest.fixture
def real_db(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    db = Session()
    ship = Shipment(id=uuid.uuid4(), shipment_ref="SHP-REAL-1")
    db.add(ship)
    db.commit()
    ship_id = ship.id

    files, deleted = {}, []

    def upload(data, name, content_type=None):
        files[f"xray-scans/{name}"] = data
        return f"xray-scans/{name}"

    def delete(path):
        deleted.append(path)
        return files.pop(path, None) is not None

    monkeypatch.setattr(settings, "ssim_enabled", True)
    monkeypatch.setattr(scans_router, "upload_file", upload)
    monkeypatch.setattr(svc, "upload_file", upload)
    monkeypatch.setattr(svc, "download_file", lambda p: files[p])
    monkeypatch.setattr(scans_router, "delete_file", delete)
    monkeypatch.setattr(scans_router, "run_detection", lambda b: [dict(KNIFE)])
    monkeypatch.setattr(scans_router, "run_cargo_detection", lambda b: dict(MODEL2_RUN))

    app = FastAPI()
    app.include_router(scans_router.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=None)
    client = TestClient(app)

    def upload_scan():
        return client.post(
            "/scans/upload",
            data={"shipment_id": str(ship_id)},
            files={"image": ("x.png", _png(add_box=True), "image/png"),
                   "reference_image": ("ref.png", _png(), "image/png")},
        )

    def fresh_count(model):
        with Session() as s:
            return s.query(model).count()

    def stored_scan():
        with Session() as s:
            [row] = s.query(Scan).all()
            return SimpleNamespace(status=row.status, processed_at=row.processed_at,
                                   image_path=row.image_path, id=row.id)

    yield SimpleNamespace(db=db, engine=engine, upload=upload_scan, files=files,
                          deleted=deleted, count=fresh_count, scan=stored_scan)
    db.close()
    engine.dispose()


def _fail_final_flush(db):
    """Make the flush that saves the 'completed' scan fail, like a lost connection."""
    @event.listens_for(db, "before_flush")
    def boom(session, flush_context, instances):
        if any(isinstance(o, Scan) and o.status == "completed" for o in session.dirty):
            raise OperationalError("UPDATE scans", {}, Exception("connection lost"))


def test_real_session_failed_final_save_marks_scan_failed(real_db):
    _fail_final_flush(real_db.db)

    r = real_db.upload()

    assert r.status_code == 500
    assert r.json() == {"detail": SAVE_ERROR}

    stored = real_db.scan()  # read back with a separate session
    assert stored.status == "failed"
    assert stored.processed_at is None
    assert real_db.count(Detection) == 0
    assert real_db.count(RiskAssessment) == 0
    assert real_db.count(ScanComparison) == 0
    assert real_db.count(CargoModelRun) == 0

    # Original X-ray kept; generated SSIM images cleaned up.
    assert stored.image_path in real_db.files
    assert sorted(real_db.deleted) == sorted([
        f"xray-scans/ssim_{stored.id}_diff_map.png",
        f"xray-scans/ssim_{stored.id}_highlighted.png",
    ])


def test_real_session_successful_upload_is_unchanged(real_db):
    r = real_db.upload()

    assert r.status_code == 201, r.text
    assert r.json()["scan"]["status"] == "completed"
    stored = real_db.scan()
    assert stored.status == "completed" and stored.processed_at is not None
    assert real_db.count(Detection) == 1
    assert real_db.count(RiskAssessment) == 1
    assert real_db.count(ScanComparison) == 1
    assert real_db.count(CargoModelRun) == 1
    assert real_db.deleted == []


def test_real_session_mark_failed_error_keeps_processing_and_files(real_db):
    """Final save AND the 'failed' update both fail: still a clean 500, nothing deleted."""
    @event.listens_for(real_db.db, "before_flush")
    def boom(session, flush_context, instances):
        if any(isinstance(o, Scan) and o.status in ("completed", "failed") for o in session.dirty):
            raise OperationalError("UPDATE scans", {}, Exception("connection lost"))

    r = real_db.upload()

    assert r.status_code == 500
    assert r.json() == {"detail": SAVE_ERROR}
    stored = real_db.scan()
    assert stored.status == "processing"  # could not be updated; never "completed"
    assert real_db.deleted == []
    assert stored.image_path in real_db.files
    assert sum(p.endswith(("_highlighted.png", "_diff_map.png")) for p in real_db.files) == 2


def test_real_session_database_down_after_failure_gives_clean_500(real_db):
    """
    The final save fails and the database then stays unreachable, so even
    reloading an expired attribute fails. The failure handling must not
    raise a second error: clean 500, scan left as it was saved, files kept.
    """
    down = {"on": False}

    @event.listens_for(real_db.db, "before_flush")
    def boom(session, flush_context, instances):
        if any(isinstance(o, Scan) and o.status == "completed" for o in session.dirty):
            down["on"] = True
            raise OperationalError("UPDATE scans", {}, Exception("connection lost"))

    @event.listens_for(real_db.engine, "before_cursor_execute")
    def unreachable(conn, cursor, statement, params, context, executemany):
        if down["on"]:
            raise OperationalError(statement, params, Exception("database unreachable"))

    r = real_db.upload()

    assert r.status_code == 500
    assert r.json() == {"detail": SAVE_ERROR}

    down["on"] = False  # database back: inspect what was stored
    stored = real_db.scan()
    assert stored.status == "processing"  # could not be marked failed; never "completed"
    assert real_db.deleted == []
    assert stored.image_path in real_db.files
