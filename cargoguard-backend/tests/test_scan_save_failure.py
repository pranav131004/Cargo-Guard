"""
POST /scans/upload when saving fails.

upload_scan saves the scan once as "processing" (commit 1), adds the
detections, risk assessment, SSIM comparison and Model 2 run, marks the
scan "completed" and calls db.flush() + db.commit() (commit 2). If anything
goes wrong before commit 2 succeeds it must:
  - roll back the incomplete results;
  - mark the scan "failed" in a new transaction (commit 3);
  - keep the original X-ray image (always);
  - delete generated SSIM images only if nothing else references them,
    and only if the scan was marked "failed";
  - answer HTTP 500 and never report the scan as completed.

FakeSession.rollback() does nothing, so these tests use a session that
behaves like a real SQLAlchemy transaction for what matters here:
commit() remembers which rows are saved, rollback() throws away everything
added since the last commit and puts the scan's saved values back.
"""
import contextlib
import uuid

import pytest
from sqlalchemy.exc import OperationalError

from app.models.models import (
    CargoModelRun,
    Detection,
    RiskAssessment,
    Scan,
    ScanComparison,
)
from app.routers import scans as scans_router
from app.services import scan_comparison_service as svc
from tests.test_inspection_stages import (  # noqa: F401 (fixtures)
    KNIFE,
    FakeSession,
    _png,
    ssim_on,
    world,
)

SAVE_ERROR = "Could not save the scan results to the database."

MODEL2_RUN = {
    "status": "completed",
    "model_name": "LDXray YOLOv8",
    "class_names": ["Laptop"],
    "categories": ["laptop"],
    "detections": [{
        "item_label": "Laptop", "canonical_name": "laptop", "confidence": 0.9,
        "bbox_x": 0.1, "bbox_y": 0.1, "bbox_width": 0.3, "bbox_height": 0.2,
        "is_prohibited": False,
    }],
    "error": None,
}


def _db_error(what):
    return OperationalError(what, {}, Exception("server closed the connection"))


class TransactionalSession(FakeSession):
    """FakeSession with real commit / rollback behaviour and failure switches."""

    def start(self, fail_flush=False, fail_commits=(), fail_query=None):
        self.fail_flush = fail_flush
        self.fail_commits = set(fail_commits)   # commit attempt numbers (1-based)
        self.fail_query = fail_query            # model whose queries raise
        self.commit_attempts = 0
        self.commits = 0
        self.rollbacks = 0
        self.flushes = 0
        self._snapshot()
        return self

    def _snapshot(self):
        self._saved_rows = list(self.rows)
        self._saved_scans = {
            id(r): (r.status, r.processed_at) for r in self.rows if isinstance(r, Scan)
        }

    def query(self, model):
        if model is self.fail_query:
            raise _db_error("SELECT")
        return super().query(model)

    @contextlib.contextmanager
    def begin_nested(self):  # savepoint used by save_cargo_run / get_cargo_run
        yield

    def flush(self):
        self.flushes += 1
        if self.fail_flush:
            raise _db_error("FLUSH")

    def commit(self):
        self.commit_attempts += 1
        if self.commit_attempts in self.fail_commits:
            raise _db_error("COMMIT")
        self.commits += 1
        self._snapshot()

    def rollback(self):
        self.rollbacks += 1
        self.rows = list(self._saved_rows)
        for r in self.rows:
            if isinstance(r, Scan) and id(r) in self._saved_scans:
                r.status, r.processed_at = self._saved_scans[id(r)]


@pytest.fixture
def store(monkeypatch):
    """
    One in-memory storage for X-rays and SSIM images, plus a record of every
    delete_file() call made by the upload endpoint.
    """
    files = {}
    deleted = []

    def upload(data, name, content_type=None):
        path = f"xray-scans/{name}"
        files[path] = data
        return path

    def delete(path):
        deleted.append(path)
        return files.pop(path, None) is not None

    monkeypatch.setattr(scans_router, "upload_file", upload)
    monkeypatch.setattr(svc, "upload_file", upload)
    monkeypatch.setattr(svc, "download_file", lambda p: files[p])
    monkeypatch.setattr(scans_router, "delete_file", delete)
    return type("Store", (), {"files": files, "deleted": deleted})


def _setup(w, monkeypatch, **switches):
    w.db.__class__ = TransactionalSession
    w.db.start(**switches)
    # Model 2 returns a completed run, so a cargo_model_runs row is pending too.
    monkeypatch.setattr(scans_router, "run_cargo_detection", lambda b: dict(MODEL2_RUN))
    monkeypatch.setattr(scans_router, "run_detection", lambda b: [dict(KNIFE)])
    return w.db


def _upload(w):
    """Upload with a reference X-ray, so SSIM runs and stores 2 generated images."""
    return w.client.post(
        "/scans/upload",
        data={"shipment_id": str(w.ship_a.id)},
        files={
            "image": ("x.png", _png(add_box=True), "image/png"),
            "reference_image": ("ref.png", _png(), "image/png"),
        },
    )


def _scan_of(w):
    [scan] = [s for s in w.db.of(Scan) if s.shipment_id == w.ship_a.id]
    return scan


def _xray_paths(files):
    return [p for p in files if not p.split("/")[-1].startswith("ssim_")]


def _ssim_paths(scan):
    return [f"xray-scans/ssim_{scan.id}_highlighted.png",
            f"xray-scans/ssim_{scan.id}_diff_map.png"]


def _assert_500(r):
    assert r.status_code == 500
    body = r.json()
    assert body == {"detail": SAVE_ERROR}
    assert "scan" not in body and "verdict" not in body


def _assert_results_rolled_back(db):
    assert db.of(Detection) == []
    assert db.of(RiskAssessment) == []
    assert db.of(ScanComparison) == []
    assert db.of(CargoModelRun) == []


# ---------------------------------------------------------------------------
# Final save fails
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("switches", [{"fail_flush": True}, {"fail_commits": {2}}],
                         ids=["flush", "commit"])
def test_failed_final_save_marks_scan_failed_keeps_xray_and_cleans_ssim_images(
        world, store, monkeypatch, switches):  # noqa: F811
    w = world
    db = _setup(w, monkeypatch, **switches)

    r = _upload(w)
    _assert_500(r)

    scan = _scan_of(w)
    # Marked failed in a separate, successful transaction; never "completed".
    assert scan.status == "failed"
    assert scan.processed_at is None
    assert db.rollbacks == 1
    assert db.commits == 2  # 1 = new "processing" scan, 2 = mark failed
    _assert_results_rolled_back(db)

    # Original X-ray kept, and the scan still points at it.
    assert scan.image_path in store.files
    assert scan.image_path not in store.deleted
    # The 2 generated SSIM images were deleted (nothing else uses them).
    assert sorted(store.deleted) == sorted(_ssim_paths(scan))
    assert not any(p in store.files for p in _ssim_paths(scan))

    # Results for this scan are not shown as a finished scan.
    r = w.client.get(f"/scans/{scan.id}/results")
    assert r.status_code == 404


def test_if_marking_failed_also_fails_scan_stays_processing_and_all_files_are_kept(
        world, store, monkeypatch):  # noqa: F811
    w = world
    db = _setup(w, monkeypatch, fail_commits={2, 3})  # final save AND mark-failed fail

    r = _upload(w)
    _assert_500(r)  # still the original, clear error

    scan = _scan_of(w)
    assert scan.status == "processing"  # could not be updated; never "completed"
    assert scan.processed_at is None
    assert db.rollbacks == 2
    _assert_results_rolled_back(db)

    # Nothing deleted: X-ray and SSIM images all kept.
    assert store.deleted == []
    assert scan.image_path in store.files
    assert all(p in store.files for p in _ssim_paths(scan))


def test_generated_image_still_referenced_elsewhere_is_kept(world, store, monkeypatch):  # noqa: F811
    w = world
    shared = "xray-scans/shared_highlight.png"
    # Another, committed comparison already uses this file.
    w.db.rows.append(ScanComparison(id=uuid.uuid4(), scan_id=uuid.uuid4(),
                                    reference_source="uploaded", status="success",
                                    difference_regions=[], highlighted_image_path=shared))
    db = _setup(w, monkeypatch, fail_commits={2})

    upload = svc.upload_file

    def upload_sharing_highlight(data, name, content_type=None):
        if name.endswith("_highlighted.png"):
            store.files[shared] = data
            return shared
        return upload(data, name, content_type)

    monkeypatch.setattr(svc, "upload_file", upload_sharing_highlight)

    _assert_500(_upload(w))
    scan = _scan_of(w)
    assert scan.status == "failed"
    assert shared in store.files and shared not in store.deleted     # kept
    assert store.deleted == [f"xray-scans/ssim_{scan.id}_diff_map.png"]
    assert scan.image_path in store.files
    assert len(db.of(ScanComparison)) == 1  # only the other scan's comparison


def test_if_references_cannot_be_checked_generated_images_are_kept(world, store, monkeypatch):  # noqa: F811
    w = world
    _setup(w, monkeypatch, fail_commits={2}, fail_query=ScanComparison)

    _assert_500(_upload(w))
    scan = _scan_of(w)
    assert scan.status == "failed"
    assert store.deleted == []
    assert all(p in store.files for p in _ssim_paths(scan))
    assert scan.image_path in store.files


def test_delete_error_does_not_mask_the_original_error(world, store, monkeypatch):  # noqa: F811
    w = world
    _setup(w, monkeypatch, fail_commits={2})

    def broken_delete(path):
        raise RuntimeError("storage is down")

    monkeypatch.setattr(scans_router, "delete_file", broken_delete)

    _assert_500(_upload(w))
    scan = _scan_of(w)
    assert scan.status == "failed"
    assert scan.image_path in store.files


# ---------------------------------------------------------------------------
# Other failure points
# ---------------------------------------------------------------------------

def test_first_save_failure_keeps_uploaded_xray_and_creates_no_scan(world, store, monkeypatch):  # noqa: F811
    w = world
    db = _setup(w, monkeypatch, fail_commits={1})

    _assert_500(_upload(w))

    assert [s for s in db.of(Scan) if s.shipment_id == w.ship_a.id] == []
    assert db.rollbacks == 1
    assert store.deleted == []
    # The uploaded X-ray is kept in storage for audit / reprocessing.
    assert len(_xray_paths(store.files)) == 1


def test_error_in_the_middle_of_processing_marks_scan_failed(world, store, monkeypatch):  # noqa: F811
    w = world
    db = _setup(w, monkeypatch)

    def broken_risk(*args, **kwargs):
        raise RuntimeError("risk engine crashed")

    monkeypatch.setattr(scans_router, "assess_risk", broken_risk)

    _assert_500(_upload(w))
    scan = _scan_of(w)
    assert scan.status == "failed"
    assert db.flushes == 0  # never reached the final save
    _assert_results_rolled_back(db)
    assert store.deleted == []  # SSIM had not run yet: nothing generated
    assert scan.image_path in store.files


def test_error_after_the_final_commit_does_not_mark_the_scan_failed(world, store, monkeypatch):  # noqa: F811
    """Once the final commit succeeded the scan IS completed: no failure handling."""
    w = world
    db = _setup(w, monkeypatch)

    def broken_explanation(*args, **kwargs):
        raise RuntimeError("explanation crashed")

    monkeypatch.setattr(scans_router, "explain_risk", broken_explanation)

    with pytest.raises(RuntimeError, match="explanation crashed"):
        _upload(w)

    scan = _scan_of(w)
    assert scan.status == "completed"
    assert db.rollbacks == 0
    assert store.deleted == []
    assert all(p in store.files for p in _ssim_paths(scan))


# ---------------------------------------------------------------------------
# Successful scan is unchanged
# ---------------------------------------------------------------------------

def test_successful_scan_is_unchanged_and_deletes_nothing(world, store, monkeypatch):  # noqa: F811
    w = world
    db = _setup(w, monkeypatch)

    r = _upload(w)

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["scan"]["status"] == "completed"
    assert body["verdict"] in ("SUSPICIOUS", "MANUAL_INSPECTION")
    assert body["ssim_comparison"]["status"] == "success"
    assert body["cargo_detections"]["status"] == "completed"
    assert db.rollbacks == 0
    assert db.commits == 2
    assert db.flushes == 1

    scan = _scan_of(w)
    assert scan.status == "completed" and scan.processed_at is not None
    assert len(db.of(Detection)) == 1
    assert len(db.of(RiskAssessment)) == 1
    assert len(db.of(CargoModelRun)) == 1
    assert len(db.of(ScanComparison)) == 1
    assert store.deleted == []
    assert scan.image_path in store.files
    assert all(p in store.files for p in _ssim_paths(scan))
