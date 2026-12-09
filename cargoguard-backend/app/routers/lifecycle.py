"""
Shipment lifecycle endpoints (read-only).

GET /shipments/{id}/detection-diff  baseline vs destination YOLO detections
GET /shipments/{id}/sensor-events   in-transit sensor events

Neither endpoint changes any data, risk score or verdict.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Detection, Officer, Scan, SensorReading, Shipment
from app.schemas.lifecycle import (
    DetectionDiffOut,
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
from app.services.inspection_stages import STAGE_DESTINATION, find_baseline_scan
from app.services.sensor_events import analyse_sensor_events, in_window

router = APIRouter(prefix="/shipments", tags=["shipment lifecycle"])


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


@router.get("/{shipment_id}/sensor-events", response_model=SensorEventsOut)
def get_sensor_events(
    shipment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Events from this shipment's sensor readings during transit: from the
    first baseline scan up to the latest destination scan (or now if the
    container has not been scanned at the destination yet).
    """
    _shipment_or_404(db, shipment_id)
    baseline = find_baseline_scan(db, shipment_id)
    destination = find_destination_scan(db, shipment_id)
    start = baseline.uploaded_at if baseline else None
    end = destination.uploaded_at if destination else None

    readings = db.query(SensorReading).filter(SensorReading.shipment_id == shipment_id).all()
    result = analyse_sensor_events(in_window(readings, start, end))
    return SensorEventsOut(
        window=TransitWindowOut(
            start=start,
            end=end,
            start_source="baseline_scan" if baseline else "none",
            end_source="destination_scan" if destination else "now",
        ),
        **result,
    )
