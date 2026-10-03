from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Officer, RiskAssessment, Scan, Shipment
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

    return DashboardSummary(
        total_shipments=total_shipments,
        total_scans_today=total_scans_today,
        high_risk_count=high_risk_count,
        pending_review_count=pending_review_count,
        risk_breakdown=risk_breakdown,
    )
