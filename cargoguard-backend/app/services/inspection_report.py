"""
Builds the combined inspection report for one shipment (Step 3).

Gathers everything stored for the shipment (invoice, baseline and
destination scans, detections, SSIM, detection difference, sensor events,
officer decisions) and runs the combined lifecycle assessment.

Read-only: nothing is written. The per-scan risk score and verdict saved at
upload time are shown unchanged next to the combined recommendation.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import (
    Container,
    Detection,
    InspectionHistory,
    IoTDevice,
    RiskAssessment,
    Scan,
    SensorEvent,
    SensorReading,
    Shipment,
)
from app.services.detection_diff import DIFF_NOTE, compute_detection_diff
from app.services.inspection_stages import (
    STAGE_DESTINATION,
    find_baseline_scan,
    resolve_container_id,
)
from app.services.cargo_run_store import get_cargo_run
from app.services.invoice_store import comparison_for_scan, get_invoice
from app.services.lifecycle_risk import LifecycleEvidence, assess_lifecycle
from app.services.risk_engine import decide_verdict
from app.services.scan_comparison_service import latest_comparison
from app.services.sensor_event_store import acknowledgements_for, review_status
from app.services.sensor_events import EVENTS_NOTE, count_by_type, in_window

STATUS_REGISTERED = "REGISTERED"
STATUS_BASELINE_DONE = "BASELINE_INSPECTED"
STATUS_IN_TRANSIT = "IN_TRANSIT"
STATUS_ARRIVED = "ARRIVED_INSPECTED"
STATUS_DECIDED = "DECIDED"


def latest_destination_scan(db: Session, shipment_id) -> Optional[Scan]:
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


def _det_dict(d: Detection) -> Dict[str, Any]:
    return {
        "id": d.id,
        "item_label": d.item_label,
        "confidence": float(d.confidence),
        "bbox_x": float(d.bbox_x),
        "bbox_y": float(d.bbox_y),
        "bbox_width": float(d.bbox_width),
        "bbox_height": float(d.bbox_height),
        "is_prohibited": bool(d.is_prohibited),
    }


def _scan_section(db: Session, scan: Optional[Scan], shipment: Shipment) -> Optional[Dict[str, Any]]:
    if scan is None:
        return None
    detections = db.query(Detection).filter(Detection.scan_id == scan.id).all()
    risk = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.scan_id == scan.id)
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )
    verdict = reason = None
    if risk is not None:
        verdict, reason = decide_verdict(
            detections, risk.risk_level, settings.verdict_suspicious_confidence
        )
    return {
        "scan": scan,
        "detections": [_det_dict(d) for d in detections],
        "scan_verdict": verdict,
        "scan_verdict_reason": reason,
        "risk_level": risk.risk_level if risk else None,
        "risk_score": float(risk.risk_score) if risk else None,
        "ssim_comparison": latest_comparison(db, scan.id),
        "invoice_comparison": comparison_for_scan(db, shipment, detections, get_cargo_run(db, scan.id)),
    }


def _lifecycle_status(baseline, destination, readings_after_baseline, decisions) -> str:
    if destination is not None and decisions:
        latest = decisions[0].decided_at
        if latest is not None and destination.uploaded_at is not None and latest >= destination.uploaded_at:
            return STATUS_DECIDED
    if destination is not None:
        return STATUS_ARRIVED
    if baseline is not None and readings_after_baseline:
        return STATUS_IN_TRANSIT
    if baseline is not None:
        return STATUS_BASELINE_DONE
    return STATUS_REGISTERED


def _timeline(shipment, invoice, baseline, destination, readings_in_window,
              assessment, decisions) -> List[Dict[str, Any]]:
    def step(name, status, at=None, detail=None):
        return {"stage": name, "status": status, "at": at, "detail": detail}

    if destination is not None:
        transit = step("In-transit monitoring", "COMPLETED", None,
                       f"{readings_in_window} sensor reading(s)")
    elif baseline is not None:
        transit = step("In-transit monitoring", "IN_PROGRESS" if readings_in_window else "WAITING",
                       None, f"{readings_in_window} sensor reading(s) so far")
    else:
        transit = step("In-transit monitoring", "NOT_STARTED")
    return [
        step("Shipment registration", "COMPLETED", shipment.created_at),
        step("Invoice processing", "COMPLETED" if invoice else "PENDING",
             invoice.updated_at if invoice else None,
             f"source: {invoice.source}" if invoice else None),
        step("Baseline inspection", "COMPLETED" if baseline else "PENDING",
             baseline.uploaded_at if baseline else None),
        transit,
        step("Destination inspection", "COMPLETED" if destination else "PENDING",
             destination.uploaded_at if destination else None),
        step("Final risk assessment", assessment["verdict"], None,
             "provisional" if assessment["assessment_stage"] != "COMPLETE" else None),
        step("Officer decision", "RECORDED" if decisions else "PENDING",
             decisions[0].decided_at if decisions else None,
             decisions[0].decision if decisions else None),
    ]


def _window_filter(query, start: Optional[datetime], end: Optional[datetime]):
    """Same window as sensor_events.in_window: start <= recorded_at <= end."""
    if start is not None:
        query = query.filter(SensorReading.recorded_at >= start)
    if end is not None:
        query = query.filter(SensorReading.recorded_at <= end)
    return query


def reading_counts_in_window(
    db: Session, shipment_id, start: Optional[datetime], end: Optional[datetime]
) -> Dict[str, int]:
    """
    Number of the shipment's readings in the window, per data source.
    Counted by the database: a shipment can hold hundreds of thousands of
    readings (one per second), far too many to load for a count.
    """
    query = db.query(SensorReading.data_source, func.count(SensorReading.id)).filter(
        SensorReading.shipment_id == shipment_id
    )
    rows = _window_filter(query, start, end).group_by(SensorReading.data_source).all()
    counts: Dict[str, int] = {}
    for source, count in rows:
        key = source or "unknown"
        counts[key] = counts.get(key, 0) + int(count)
    return counts


def has_readings_since(db: Session, shipment_id, start: Optional[datetime]) -> bool:
    query = db.query(SensorReading.id).filter(SensorReading.shipment_id == shipment_id)
    return _window_filter(query, start, None).first() is not None


def build_inspection_report(db: Session, shipment: Shipment) -> Dict[str, Any]:
    baseline = find_baseline_scan(db, shipment.id)
    destination = latest_destination_scan(db, shipment.id)
    invoice = get_invoice(db, shipment.id)

    container_id = resolve_container_id(db, shipment.id)
    container = (
        db.query(Container).filter(Container.id == container_id).first()
        if container_id is not None else None
    )

    base_section = _scan_section(db, baseline, shipment)
    dest_section = _scan_section(db, destination, shipment)
    current_section = dest_section or base_section

    # Detection difference
    diff_rows: List[Dict[str, Any]] = []
    if base_section and dest_section:
        diff_rows = compute_detection_diff(base_section["detections"], dest_section["detections"])

    # Transit window and sensors
    start = baseline.uploaded_at if baseline else None
    end = destination.uploaded_at if destination else None
    sources = reading_counts_in_window(db, shipment.id, start, end)
    window_reading_count = sum(sources.values())
    after_baseline = has_readings_since(db, shipment.id, start) if baseline else False

    events = (
        db.query(SensorEvent)
        .filter(SensorEvent.shipment_id == shipment.id)
        .order_by(SensorEvent.started_at.asc())
        .all()
    )
    acks = acknowledgements_for(db, [e.id for e in events])
    event_dicts = []
    for e in events:
        e_acks = acks.get(e.id, [])
        event_dicts.append({
            "id": e.id,
            "event_type": e.event_type,
            "severity": e.severity,
            "started_at": e.started_at,
            "ended_at": e.ended_at,
            "latitude": float(e.latitude) if e.latitude is not None else None,
            "longitude": float(e.longitude) if e.longitude is not None else None,
            "message": e.message,
            "container_id": e.container_id,
            "review_status": review_status(e_acks),
            "acknowledgements": [
                {"action": a.action, "remarks": a.remarks, "officer_id": a.officer_id,
                 "created_at": a.created_at}
                for a in e_acks
            ],
            "in_transit_window": bool(in_window([e], start, end, attr="started_at")),
        })
    transit_events = [e for e in event_dicts if e["in_transit_window"]]

    decisions = (
        db.query(InspectionHistory)
        .filter(InspectionHistory.shipment_id == shipment.id)
        .order_by(InspectionHistory.decided_at.desc())
        .all()
    )

    evidence = LifecycleEvidence(
        has_invoice=invoice is not None,
        invoice_comparison=current_section["invoice_comparison"] if current_section else None,
        baseline_detections=base_section["detections"] if base_section else None,
        destination_detections=dest_section["detections"] if dest_section else None,
        ssim=dest_section["ssim_comparison"] if dest_section else None,
        diff_rows=diff_rows,
        sensor_reading_count=window_reading_count,
        sensor_sources=sources,
        sensor_events=transit_events,
        has_registered_device=(
            container is not None
            and db.query(IoTDevice).filter(IoTDevice.container_id == container.id).first() is not None
        ),
        suspicious_confidence=settings.verdict_suspicious_confidence,
        ssim_review_below=settings.lifecycle_ssim_review_below,
    )
    assessment = assess_lifecycle(evidence)

    return {
        "generated_at": datetime.now(timezone.utc),
        "shipment": shipment,
        "container": (
            {"id": container.id, "container_number": container.container_number,
             "status": container.status, "monitoring_mode": container.monitoring_mode}
            if container else None
        ),
        "lifecycle_status": _lifecycle_status(baseline, destination, after_baseline, decisions),
        "timeline": _timeline(shipment, invoice, baseline, destination, window_reading_count,
                              assessment, decisions),
        "invoice": invoice,
        "baseline": base_section,
        "destination": dest_section,
        "detection_diff": {"rows": diff_rows, "note": DIFF_NOTE},
        "sensors": {
            "window_start": start,
            "window_end": end,
            "reading_count": window_reading_count,
            "data_sources": sources,
            "events": event_dicts,
            "counts": count_by_type(transit_events),
            "note": EVENTS_NOTE,
        },
        "assessment": assessment,
        "decisions": decisions,
    }
