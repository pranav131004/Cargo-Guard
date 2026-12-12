"""
Stores sensor events (sensor_events table) and officer acknowledgements.

Event generation is safe to retry:
- Each event has a unique event_key "<event_type>:<shipment_id>:<anchor_reading_id>".
  Processing the same readings again finds the same keys and creates nothing.
- An existing event may only be EXTENDED when new readings continue it
  (later end time, more supporting readings, a more extreme peak, or a
  door that is now closed again). Its type, start, anchor reading, place,
  severity, shipment and container never change.
- Events are never deleted here, even if a limit is changed later.
- Acknowledgements are separate, append-only rows, so the original
  evidence is never rewritten.
"""
import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import SensorEvent, SensorEventAcknowledgement, SensorReading
from app.services.inspection_stages import resolve_container_id
from app.services.sensor_events import DOOR_OPEN, SensorLimits, detect_events

logger = logging.getLogger(__name__)

ACK_ACKNOWLEDGED = "ACKNOWLEDGED"
ACK_AUTHORISED = "AUTHORISED"
ACK_ACTIONS = (ACK_ACKNOWLEDGED, ACK_AUTHORISED)

REVIEW_UNREVIEWED = "UNREVIEWED"


class AcknowledgementError(ValueError):
    pass


def event_key(event_type: str, shipment_id, anchor_reading_id) -> str:
    return f"{event_type}:{shipment_id}:{anchor_reading_id}"


def _ids(values) -> List[str]:
    return [str(v) for v in values]


def _more_extreme(new_peak, old_peak, direction: Optional[str]) -> bool:
    if new_peak is None:
        return False
    if old_peak is None:
        return True
    if direction == "low":
        return float(new_peak) < float(old_peak)
    return float(new_peak) > float(old_peak)


def _extend(row: SensorEvent, ev: Dict[str, Any]) -> bool:
    """Grow an existing event with a newer view of it. Never shrinks it."""
    new_ids = _ids(ev["reading_ids"])
    old_ids = list(row.reading_ids or [])
    known = set(old_ids)  # a long event (e.g. LONG_STOP) can hold tens of thousands of ids
    added = [i for i in new_ids if i not in known]

    old_end = row.ended_at
    new_end = ev["ended_at"]
    later_end = new_end is not None and (old_end is None or new_end > old_end)
    # A threshold event's end only moves forward; a door event's open end
    # (None) is filled once when the door closes.
    if old_end is not None and new_end is None:
        later_end = False

    direction = (row.details or {}).get("direction")
    peak_changed = _more_extreme(ev["peak_value"], row.peak_value, direction)

    if not (added or later_end or peak_changed):
        return False

    row.reading_ids = old_ids + added
    if len(ev["readings"]) >= len(row.readings or []):
        row.readings = ev["readings"]
    if later_end:
        row.ended_at = new_end
    if peak_changed:
        row.peak_value = ev["peak_value"]
    merged = dict(row.details or {})
    merged.update(ev["details"] or {})
    row.details = merged
    row.message = ev["message"]
    row.updated_at = datetime.now(timezone.utc)
    return True


def process_shipment_events(
    db: Session,
    shipment_id: uuid.UUID,
    limits: Optional[SensorLimits] = None,
    _retry: bool = True,
) -> Dict[str, int]:
    """
    Detect events in ALL of the shipment's readings and store new ones.
    Returns {"created", "extended", "unchanged", "total_events"}. Commits.
    """
    readings = db.query(SensorReading).filter(SensorReading.shipment_id == shipment_id).all()
    detected = detect_events(readings, limits)

    existing = {
        row.event_key: row
        for row in db.query(SensorEvent).filter(SensorEvent.shipment_id == shipment_id).all()
    }

    fallback_container = None
    fallback_done = False
    created = extended = unchanged = 0

    for ev in detected:
        key = event_key(ev["event_type"], shipment_id, ev["anchor_reading_id"])
        row = existing.get(key)
        if row is not None:
            if _extend(row, ev):
                extended += 1
            else:
                unchanged += 1
            continue

        container_id = ev["container_id"]
        if container_id is None:
            if not fallback_done:
                fallback_container = resolve_container_id(db, shipment_id)
                fallback_done = True
            container_id = fallback_container

        row = SensorEvent(
            event_key=key,
            shipment_id=shipment_id,
            container_id=container_id,
            anchor_reading_id=ev["anchor_reading_id"],
            event_type=ev["event_type"],
            severity=ev["severity"],
            started_at=ev["started_at"],
            ended_at=ev["ended_at"],
            latitude=ev["latitude"],
            longitude=ev["longitude"],
            peak_value=ev["peak_value"],
            message=ev["message"],
            details=ev["details"] or {},
            reading_ids=_ids(ev["reading_ids"]),
            readings=ev["readings"],
        )
        db.add(row)
        existing[key] = row
        created += 1

    try:
        db.commit()
    except IntegrityError:
        # Another run stored the same event_key at the same moment.
        db.rollback()
        if _retry:
            return process_shipment_events(db, shipment_id, limits, _retry=False)
        raise

    return {
        "created": created,
        "extended": extended,
        "unchanged": unchanged,
        "total_events": len(existing),
    }


# Last automatic run per shipment (time.monotonic()), for the throttle below,
# and shipments whose automatic run is still in progress
_last_auto_run: Dict[uuid.UUID, float] = {}
_auto_running: set = set()
_last_auto_run_lock = threading.Lock()


def _door_changed(db: Session, shipment_id: uuid.UUID, reading: Any) -> bool:
    """True if this reading opens or closes the door (vs the previous reading)."""
    if reading is None or getattr(reading, "door_open", None) is None:
        return False
    previous = (
        db.query(SensorReading.door_open)
        .filter(
            # container_id first: served by idx_sensor_readings_container
            # (container_id, recorded_at DESC) instead of a full table scan
            SensorReading.container_id == reading.container_id,
            SensorReading.shipment_id == shipment_id,
            SensorReading.recorded_at < reading.recorded_at,
            SensorReading.door_open.isnot(None),
        )
        .order_by(SensorReading.recorded_at.desc())
        .first()
    )
    if previous is None:
        return bool(reading.door_open)
    return bool(previous[0]) != bool(reading.door_open)


def _claim_auto_run(shipment_id: uuid.UUID, force: bool) -> bool:
    """Record a run and return True, unless one ran less than the interval ago."""
    interval = float(settings.sensor_events_min_interval_seconds or 0)
    now = time.monotonic()
    with _last_auto_run_lock:
        if not force and shipment_id in _auto_running:
            return False  # the run in progress (or the next one) includes this reading
        last = _last_auto_run.get(shipment_id)
        if not force and interval > 0 and last is not None and now - last < interval:
            return False
        _last_auto_run[shipment_id] = now
        _auto_running.add(shipment_id)
        return True


def process_after_reading(db: Session, shipment_id: uuid.UUID, reading: Any = None) -> None:
    """
    Best effort after a new reading is saved. Never raises.

    Each run reads ALL of the shipment's readings, so it runs at most once per
    shipment every SENSOR_EVENTS_MIN_INTERVAL_SECONDS. A skipped reading is
    included in the next run (the next reading after the interval). A reading
    that opens or closes the door is processed at once.
    """
    try:
        if not _claim_auto_run(shipment_id, force=_door_changed(db, shipment_id, reading)):
            return
        try:
            process_shipment_events(db, shipment_id)
        finally:
            with _last_auto_run_lock:
                _auto_running.discard(shipment_id)
    except Exception:  # noqa: BLE001 - must never break sensor ingest
        logger.exception("Sensor event processing failed for shipment %s", shipment_id)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass


def acknowledgements_for(db: Session, event_ids) -> Dict[Any, List[SensorEventAcknowledgement]]:
    ids = set(event_ids)
    out: Dict[Any, List[SensorEventAcknowledgement]] = {i: [] for i in ids}
    if not ids:
        return out
    rows = (
        db.query(SensorEventAcknowledgement)
        .filter(SensorEventAcknowledgement.event_id.in_(list(ids)))
        .order_by(SensorEventAcknowledgement.created_at.asc())
        .all()
    )
    for ack in rows:
        out[ack.event_id].append(ack)
    return out


def review_status(acks: List[SensorEventAcknowledgement]) -> str:
    actions = {a.action for a in acks}
    if ACK_AUTHORISED in actions:
        return ACK_AUTHORISED
    if ACK_ACKNOWLEDGED in actions:
        return ACK_ACKNOWLEDGED
    return REVIEW_UNREVIEWED


def acknowledge_event(
    db: Session,
    event: SensorEvent,
    officer_id: uuid.UUID,
    action: str,
    remarks: Optional[str],
) -> SensorEventAcknowledgement:
    """
    Adds one acknowledgement row. The event row itself is not changed.
    AUTHORISED is only for DOOR_OPEN events and needs remarks.
    """
    action = (action or "").strip().upper()
    remarks = (remarks or "").strip() or None
    if action not in ACK_ACTIONS:
        raise AcknowledgementError(f"action must be one of {', '.join(ACK_ACTIONS)}")
    if action == ACK_AUTHORISED:
        if event.event_type != DOOR_OPEN:
            raise AcknowledgementError("Only a DOOR_OPEN event can be marked AUTHORISED")
        if not remarks or len(remarks) < 3:
            raise AcknowledgementError("Remarks are required when marking a door opening AUTHORISED")
    ack = SensorEventAcknowledgement(
        event_id=event.id,
        officer_id=officer_id,
        action=action,
        remarks=remarks,
    )
    db.add(ack)
    db.commit()
    db.refresh(ack)
    return ack
