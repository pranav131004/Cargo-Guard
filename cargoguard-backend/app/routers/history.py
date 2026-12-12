import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import InspectionHistory, Officer, Shipment
from app.schemas.schemas import InspectionCaseOut, InspectionDecisionCreate, InspectionDecisionOut
from app.services.inspection_cases import list_cases

router = APIRouter(tags=["history"])


@router.post("/inspections", response_model=InspectionDecisionOut, status_code=201)
def record_decision(
    payload: InspectionDecisionCreate,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    shipment = db.query(Shipment).filter(Shipment.id == payload.shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")

    entry = InspectionHistory(
        shipment_id=payload.shipment_id,
        officer_id=current_officer.id,
        decision=payload.decision,
        notes=payload.notes,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.get("/inspections/cases", response_model=list[InspectionCaseOut])
def list_inspection_cases(
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Every shipment as an inspection case with its workflow stage, container,
    origin / destination scans and combined verdict (from the inspection
    report). Newest first. Read-only.
    """
    return list_cases(db)


@router.get("/history", response_model=list[InspectionDecisionOut])
def list_history(
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    return (
        db.query(InspectionHistory)
        .order_by(InspectionHistory.decided_at.desc())
        .all()
    )
