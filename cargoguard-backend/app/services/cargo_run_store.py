"""
Save and load Model 2 runs (table cargo_model_runs, one row per scan).

Both functions are best effort: Model 2 is extra information for invoice
matching, so a missing table (migration not run yet) or a DB error must
never break a scan upload or a results page. They use a SAVEPOINT so a
failed statement does not spoil the rest of the request's transaction.
"""
import logging
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.models import CargoModelRun

logger = logging.getLogger(__name__)


def save_cargo_run(db: Session, scan_id, run: Optional[Dict[str, Any]]) -> bool:
    """Store the run for this scan. Returns True if saved. Does not commit."""
    if not run:
        return False
    try:
        with db.begin_nested():
            db.add(CargoModelRun(
                scan_id=scan_id,
                status=run["status"],
                model_name=run["model_name"],
                class_names=run.get("class_names") or [],
                categories=run.get("categories") or [],
                detections=run.get("detections") or [],
                error_message=run.get("error"),
            ))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Could not save Model 2 results for scan %s (did you run "
            "migration_cargo_model_runs.sql?): %s", scan_id, exc,
        )
        return False


def get_cargo_run(db: Session, scan_id) -> Optional[CargoModelRun]:
    """The saved Model 2 run for this scan, or None (also on any DB error)."""
    if scan_id is None:
        return None
    try:
        with db.begin_nested():
            row = db.query(CargoModelRun).filter(CargoModelRun.scan_id == scan_id).first()
        return row if isinstance(row, CargoModelRun) else None
    except Exception as exc:  # noqa: BLE001
        logger.debug("No Model 2 run loaded for scan %s: %s", scan_id, exc)
        return None


def run_as_dict(run: Any) -> Optional[Dict[str, Any]]:
    """A run as a plain dict, whether it is a fresh result dict or a DB row."""
    if run is None:
        return None
    if isinstance(run, dict):
        return run
    return {
        "status": run.status,
        "model_name": run.model_name,
        "class_names": list(run.class_names or []),
        "categories": list(run.categories or []),
        "detections": list(run.detections or []),
        "error": run.error_message,
    }
