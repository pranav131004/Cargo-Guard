"""
POST /scans/upload when the final database save fails.

scans.upload_scan saves the scan once as "processing", then adds the
detections, risk assessment, SSIM comparison and Model 2 run, marks the
scan "completed" and calls db.flush() + db.commit(). If either of those
fails it must roll back, answer HTTP 500 and never report the scan as
completed.

FakeSession.rollback() does nothing, so these tests use a session that
behaves like a real SQLAlchemy transaction for what matters here:
commit() remembers which rows are saved, and rollback() throws away
everything added since the last commit and puts the scan's saved values
back (SQLAlchemy expires the object and reloads it from the database).
"""
import contextlib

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


class TransactionalSession(FakeSession):
    """FakeSession with real commit / rollback behaviour and a failure switch."""

    fail_on = None  # None, "flush" or "commit" (the final commit)

    def start(self, fail_on=None):
        self.fail_on = fail_on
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

    @contextlib.contextmanager
    def begin_nested(self):  # savepoint used by save_cargo_run / get_cargo_run
        yield

    def flush(self):
        self.flushes += 1
        if self.fail_on == "flush":
            raise OperationalError("FLUSH", {}, Exception("server closed the connection"))

    def commit(self):
        # The first commit saves the new "processing" scan; the next one is
        # the final commit in upload_scan.
        if self.fail_on == "commit" and self.commits >= 1:
            raise OperationalError("COMMIT", {}, Exception("server closed the connection"))
        self.commits += 1
        self._snapshot()

    def rollback(self):
        self.rollbacks += 1
        self.rows = list(self._saved_rows)
        for r in self.rows:
            if isinstance(r, Scan) and id(r) in self._saved_scans:
                r.status, r.processed_at = self._saved_scans[id(r)]


def _upload_with_reference(w, monkeypatch):
    """Upload with a reference X-ray, so an SSIM comparison row is created too."""
    monkeypatch.setattr(scans_router, "run_detection", lambda b: [dict(KNIFE)])
    return w.client.post(
        "/scans/upload",
        data={"shipment_id": str(w.ship_a.id)},
        files={
            "image": ("x.png", _png(add_box=True), "image/png"),
            "reference_image": ("ref.png", _png(), "image/png"),
        },
    )


def _use_transactional_session(w, monkeypatch, fail_on):
    w.db.__class__ = TransactionalSession
    w.db.start(fail_on)
    # Model 2 returns a completed run, so a cargo_model_runs row is pending
    # in the transaction too.
    monkeypatch.setattr(scans_router, "run_cargo_detection", lambda b: dict(MODEL2_RUN))
    return w.db


@pytest.mark.parametrize("fail_on", ["flush", "commit"])
def test_failed_final_save_rolls_back_and_returns_500(world, monkeypatch, fail_on):  # noqa: F811
    w = world
    db = _use_transactional_session(w, monkeypatch, fail_on)

    r = _upload_with_reference(w, monkeypatch)

    # The API answers 500 with a clear message and no scan result.
    assert r.status_code == 500
    body = r.json()
    assert body == {"detail": SAVE_ERROR}
    assert "scan" not in body and "verdict" not in body

    # The rollback ran exactly once and the final commit never succeeded.
    assert db.rollbacks == 1
    assert db.commits == 1  # only the first save of the "processing" scan
    assert db.flushes == 1

    # The scan is not recorded as completed.
    [scan] = [s for s in db.of(Scan) if s.shipment_id == w.ship_a.id]
    assert scan.status == "processing"
    assert scan.processed_at is None

    # None of the pending results were kept.
    assert db.of(Detection) == []
    assert db.of(RiskAssessment) == []
    assert db.of(ScanComparison) == []
    assert db.of(CargoModelRun) == []

    # Asking for this scan's results does not show it as a finished scan.
    r = w.client.get(f"/scans/{scan.id}/results")
    assert r.status_code == 404
    assert r.json()["detail"] == "Risk assessment not found for this scan"


def test_same_session_without_failure_completes_the_scan(world, monkeypatch):  # noqa: F811
    """Control: the transactional session itself does not cause the 500."""
    w = world
    db = _use_transactional_session(w, monkeypatch, fail_on=None)

    r = _upload_with_reference(w, monkeypatch)

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["scan"]["status"] == "completed"
    assert body["verdict"] in ("SUSPICIOUS", "MANUAL_INSPECTION")
    assert db.rollbacks == 0
    assert db.commits == 2
    assert db.flushes == 1

    [scan] = [s for s in db.of(Scan) if s.shipment_id == w.ship_a.id]
    assert scan.status == "completed" and scan.processed_at is not None
    assert len(db.of(Detection)) == 1
    assert len(db.of(RiskAssessment)) == 1
    assert len(db.of(CargoModelRun)) == 1
    assert len(db.of(ScanComparison)) == 1
    assert body["ssim_comparison"]["status"] == "success"
