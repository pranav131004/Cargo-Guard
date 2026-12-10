"""
Shipment lifecycle endpoints (read-only).

GET  /shipments/{id}/detection-diff          baseline vs destination YOLO detections
GET  /shipments/{id}/sensor-events           stored sensor events + acknowledgements
POST /shipments/{id}/sensor-events/process   detect and store events (safe to retry)
GET  /sensor-events/{event_id}               one event
GET  /shipments/{id}/inspection-report       combined report + lifecycle verdict
POST /sensor-events/{event_id}/acknowledge   officer acknowledges / authorises it

None of these change any risk score or verdict.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import (
    Detection,
    Officer,
    Scan,
    SensorEvent,
    SensorReading,
    Shipment,
)
from app.schemas.lifecycle import (
    DetectionDiffOut,
    InspectionReportOut,
    ProcessEventsOut,
    SensorEventAckIn,
    SensorEventOut,
    SensorEventsOut,
    StageScanOut,
    TransitWindowOut,
)
from app.services.detection_diff import (
    DIFF_NOTE,
    NEWLY_DETECTED,
    NO_LONGER_DETECTED,
    PERSISTENT,
    compute_detection_diff,
)
from app.services.inspection_report import build_inspection_report
from app.services.inspection_stages import STAGE_DESTINATION, find_baseline_scan
from app.services.sensor_event_store import (
    ACK_AUTHORISED,
    AcknowledgementError,
    acknowledge_event,
    acknowledgements_for,
    process_shipment_events,
    review_status,
)
from app.services.sensor_events import (
    ALERT,
    DOOR_OPEN,
    EVENTS_NOTE,
    NOT_AVAILABLE,
    OK,
    REVIEW,
    SensorLimits,
    count_by_type,
    in_window,
)

router = APIRouter(prefix="/shipments", tags=["shipment lifecycle"])
events_router = APIRouter(prefix="/sensor-events", tags=["shipment lifecycle"])


def _shipment_or_404(db: Session, shipment_id: uuid.UUID) -> Shipment:
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return shipment


def find_destination_scan(
    db: Session,
    shipment_id: uuid.UUID,
    destination_scan_id: Optional[uuid.UUID] = None,
) -> Optional[Scan]:
    """
    The given destination scan (must belong to this shipment), else the
    shipment's LATEST completed destination scan.
    """
    if destination_scan_id is not None:
        scan = (
            db.query(Scan)
            .filter(Scan.id == destination_scan_id, Scan.shipment_id == shipment_id)
            .first()
        )
        if scan is None:
            raise HTTPException(status_code=404, detail="Scan not found for this shipment")
        if scan.inspection_stage != STAGE_DESTINATION:
            raise HTTPException(status_code=400, detail="That scan is not a DESTINATION_INSPECTION scan")
        return scan
    return (
        db.query(Scan)
        .filter(
            Scan.shipment_id == shipment_id,
            Scan.inspection_stage == STAGE_DESTINATION,
            Scan.status == "completed",
        )
        .order_by(Scan.uploaded_at.desc())
        .first()
    )


@router.get("/{shipment_id}/detection-diff", response_model=DetectionDiffOut)
def get_detection_diff(
    shipment_id: uuid.UUID,
    destination_scan_id: Optional[uuid.UUID] = Query(None),
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Per YOLO class: count in the shipment's first baseline scan vs the
    destination scan (latest one, or destination_scan_id), with status
    NEWLY_DETECTED / PERSISTENT / NO_LONGER_DETECTED.
    """
    _shipment_or_404(db, shipment_id)
    baseline = find_baseline_scan(db, shipment_id)
    destination = find_destination_scan(db, shipment_id, destination_scan_id)

    missing = []
    if baseline is None:
        missing.append("baseline scan (BASELINE_INSPECTION)")
    if destination is None:
        missing.append("destination scan (DESTINATION_INSPECTION)")
    if missing:
        return DetectionDiffOut(
            status="not_available",
            message="Cannot compare yet. Missing: " + " and ".join(missing) + ".",
            baseline_scan=StageScanOut.model_validate(baseline) if baseline else None,
            destination_scan=StageScanOut.model_validate(destination) if destination else None,
            note=DIFF_NOTE,
        )

    base_dets = db.query(Detection).filter(Detection.scan_id == baseline.id).all()
    dest_dets = db.query(Detection).filter(Detection.scan_id == destination.id).all()
    rows = compute_detection_diff(base_dets, dest_dets)
    return DetectionDiffOut(
        status="success",
        baseline_scan=StageScanOut.model_validate(baseline),
        destination_scan=StageScanOut.model_validate(destination),
        rows=rows,
        newly_detected=sum(r["status"] == NEWLY_DETECTED for r in rows),
        persistent=sum(r["status"] == PERSISTENT for r in rows),
        no_longer_detected=sum(r["status"] == NO_LONGER_DETECTED for r in rows),
        note=DIFF_NOTE,
    )


def _event_out(event: SensorEvent, acks, start=None, end=None) -> SensorEventOut:
    out = SensorEventOut.model_validate(event)
    out.acknowledgements = acks
    out.review_status = review_status(acks)
    out.in_transit_window = bool(in_window([event], start, end, attr="started_at"))
    return out


def _window_status(reading_count: int, events) -> str:
    if reading_count == 0 and not events:
        return NOT_AVAILABLE
    if any(
        e.event_type == DOOR_OPEN and e.review_status != ACK_AUTHORISED for e in events
    ):
        return ALERT
    if events:
        return REVIEW
    return OK


@router.get("/{shipment_id}/sensor-events", response_model=SensorEventsOut)
def get_sensor_events(
    shipment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    The shipment's STORED sensor events (all of them), each with its
    acknowledgements and whether it falls in the transit window (first
    baseline scan -> latest destination scan, or now). status and counts
    cover the transit window only. Read-only: run
    POST /shipments/{id}/sensor-events/process to detect new events
    (new ESP32 readings do this automatically).
    """
    _shipment_or_404(db, shipment_id)
    baseline = find_baseline_scan(db, shipment_id)
    destination = find_destination_scan(db, shipment_id)
    start = baseline.uploaded_at if baseline else None
    end = destination.uploaded_at if destination else None

    readings = db.query(SensorReading).filter(SensorReading.shipment_id == shipment_id).all()
    rows = (
        db.query(SensorEvent)
        .filter(SensorEvent.shipment_id == shipment_id)
        .order_by(SensorEvent.started_at.asc())
        .all()
    )
    acks = acknowledgements_for(db, [r.id for r in rows])
    events = [_event_out(r, acks.get(r.id, []), start, end) for r in rows]
    in_transit = [e for e in events if e.in_transit_window]

    return SensorEventsOut(
        status=_window_status(len(in_window(readings, start, end)), in_transit),
        window=TransitWindowOut(
            start=start,
            end=end,
            start_source="baseline_scan" if baseline else "none",
            end_source="destination_scan" if destination else "now",
        ),
        reading_count=len(in_window(readings, start, end)),
        events=events,
        counts=count_by_type(in_transit),
        unreviewed_count=sum(e.review_status == "UNREVIEWED" for e in in_transit),
        limits=SensorLimits.from_settings().as_dict(),
        note=EVENTS_NOTE,
    )


@router.post("/{shipment_id}/sensor-events/process", response_model=ProcessEventsOut)
def process_sensor_events(
    shipment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Detect events in all of the shipment's sensor readings and store new
    ones. Safe to call any number of times: an event already stored is
    never duplicated or deleted (it can only be extended by newer readings).
    """
    _shipment_or_404(db, shipment_id)
    return ProcessEventsOut(**process_shipment_events(db, shipment_id))


def _event_or_404(db: Session, event_id: uuid.UUID) -> SensorEvent:
    event = db.query(SensorEvent).filter(SensorEvent.id == event_id).first()
    if event is None:
        raise HTTPException(status_code=404, detail="Sensor event not found")
    return event


@events_router.get("/{event_id}", response_model=SensorEventOut)
def get_sensor_event(
    event_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    event = _event_or_404(db, event_id)
    acks = acknowledgements_for(db, [event.id]).get(event.id, [])
    baseline = find_baseline_scan(db, event.shipment_id)
    destination = find_destination_scan(db, event.shipment_id)
    return _event_out(
        event, acks,
        baseline.uploaded_at if baseline else None,
        destination.uploaded_at if destination else None,
    )


@events_router.post("/{event_id}/acknowledge", response_model=SensorEventOut, status_code=201)
def acknowledge_sensor_event(
    event_id: uuid.UUID,
    payload: SensorEventAckIn,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Record that the logged-in officer reviewed this event.
    action ACKNOWLEDGED: seen and reviewed.
    action AUTHORISED: the door opening was authorised (DOOR_OPEN only;
    remarks required, e.g. "Customs seal check at JNPT, permit 1234").
    Adds a new acknowledgement row; the event itself is never changed.
    """
    event = _event_or_404(db, event_id)
    try:
        acknowledge_event(db, event, current_officer.id, payload.action, payload.remarks)
    except AcknowledgementError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return get_sensor_event(event_id, db, current_officer)


@router.get("/{shipment_id}/inspection-report", response_model=InspectionReportOut)
def get_inspection_report(
    shipment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Combined inspection report for one shipment: overview, lifecycle
    timeline, invoice, baseline and destination scans (with their own
    per-scan verdicts), detection difference, SSIM, sensor events, officer
    decisions, and ONE combined recommendation (SAFE / SUSPICIOUS /
    MANUAL_INSPECTION) with the factors and rule that produced it.
    Read-only. The officer records the final decision with POST /inspections.
    """
    shipment = _shipment_or_404(db, shipment_id)
    return build_inspection_report(db, shipment)
