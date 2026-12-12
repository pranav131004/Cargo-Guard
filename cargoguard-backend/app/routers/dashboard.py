from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import (
    Container,
    IoTDevice,
    Officer,
    RiskAssessment,
    Scan,
    SensorEvent,
    Shipment,
)
from app.services.digital_twin import freshness
from app.services.inspection_cases import CASE_STAGES, list_cases
from app.services.inspection_report import _EVENT_LIST_OPTIONS
from app.services.sensor_event_store import REVIEW_UNREVIEWED, acknowledgements_for, review_status
from app.schemas.schemas import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def get_summary(
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    total_shipments = db.query(func.count(Shipment.id)).scalar() or 0

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    total_scans_today = (
        db.query(func.count(Scan.id)).filter(Scan.uploaded_at >= today_start).scalar() or 0
    )

    high_risk_count = (
        db.query(func.count(RiskAssessment.id))
        .filter(RiskAssessment.risk_level.in_(["high", "critical"]))
        .scalar()
        or 0
    )

    pending_review_count = (
        db.query(func.count(Scan.id)).filter(Scan.status == "processing").scalar() or 0
    )

    breakdown_rows = (
        db.query(RiskAssessment.risk_level, func.count(RiskAssessment.id))
        .group_by(RiskAssessment.risk_level)
        .all()
    )
    risk_breakdown = {level: count for level, count in breakdown_rows}
    for level in ["low", "medium", "high", "critical"]:
        risk_breakdown.setdefault(level, 0)

    # Containers and devices (live status from last_seen, like the Digital Twin)
    containers = db.query(Container.id, Container.container_number).all()
    numbers = {c.id: c.container_number for c in containers}
    now = datetime.now(timezone.utc)
    devices = {"total": 0, "ONLINE": 0, "STALE": 0, "OFFLINE": 0}
    for (last_seen,) in db.query(IoTDevice.last_seen_at).all():
        devices["total"] += 1
        devices[freshness(last_seen, now)] += 1

    # Inspection cases (stage and combined verdict from the inspection report)
    cases = list_cases(db)
    stages = {stage: 0 for stage in CASE_STAGES}
    verdicts = {"SAFE": 0, "SUSPICIOUS": 0, "MANUAL_INSPECTION": 0}
    for case in cases:
        stages[case["stage"]] = stages.get(case["stage"], 0) + 1
        if case["destination_scan"] and case["verdict"] in verdicts:
            verdicts[case["verdict"]] += 1

    # Sensor events: newest across all containers, and unreviewed alerts
    # Listed without their evidence columns (see inspection_report._EVENT_LIST_OPTIONS)
    recent = (db.query(SensorEvent).options(*_EVENT_LIST_OPTIONS)
              .order_by(SensorEvent.started_at.desc()).limit(8).all())
    alerts = (db.query(SensorEvent.id)
              .filter(SensorEvent.severity == "ALERT").all())
    acks = acknowledgements_for(db, [e.id for e in recent] + [e.id for e in alerts])
    recent_events = [{
        "id": e.id,
        "event_type": e.event_type,
        "severity": e.severity,
        "started_at": e.started_at,
        "message": e.message,
        "container_id": e.container_id,
        "container_number": numbers.get(e.container_id),
        "shipment_id": e.shipment_id,
        "review_status": review_status(acks.get(e.id, [])),
    } for e in recent]
    unreviewed_alerts = sum(
        1 for e in alerts if review_status(acks.get(e.id, [])) == REVIEW_UNREVIEWED
    )

    return DashboardSummary(
        total_shipments=total_shipments,
        total_scans_today=total_scans_today,
        high_risk_count=high_risk_count,
        pending_review_count=pending_review_count,
        risk_breakdown=risk_breakdown,
        processing_scans=pending_review_count,
        containers_total=len(containers),
        devices=devices,
        inspection_stages=stages,
        verdicts=verdicts,
        unreviewed_alerts=unreviewed_alerts,
        recent_events=recent_events,
    )
