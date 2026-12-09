import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Officer, Shipment, ShipmentInvoice
from app.schemas.invoice import InvoiceIn, InvoiceOut
from app.schemas.schemas import ShipmentCreate, ShipmentOut

router = APIRouter(prefix="/shipments", tags=["shipments"])


@router.post("", response_model=ShipmentOut, status_code=201)
def create_shipment(
    payload: ShipmentCreate,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    existing = db.query(Shipment).filter(Shipment.shipment_ref == payload.shipment_ref).first()
    if existing:
        raise HTTPException(status_code=400, detail="Shipment reference already exists")

    shipment = Shipment(**payload.model_dump(), created_by=current_officer.id)
    db.add(shipment)
    db.commit()
    db.refresh(shipment)
    return shipment


@router.get("", response_model=list[ShipmentOut])
def list_shipments(
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    return db.query(Shipment).order_by(Shipment.created_at.desc()).all()


@router.get("/{shipment_id}", response_model=ShipmentOut)
def get_shipment(
    shipment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return shipment


@router.put("/{shipment_id}/invoice", response_model=InvoiceOut)
def put_invoice(
    shipment_id: uuid.UUID,
    payload: InvoiceIn,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Save (or replace) the shipment's invoice. Accepts Gayatri's OCR + Mistral
    JSON: items may use "name" or "description", with optional quantity,
    weight and unit. Invalid JSON or items without a name -> 422.
    """
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")

    items = [i.model_dump(exclude_none=True) for i in payload.items]
    row = (
        db.query(ShipmentInvoice)
        .filter(ShipmentInvoice.shipment_id == shipment_id)
        .first()
    )
    if row is None:
        row = ShipmentInvoice(shipment_id=shipment_id)
        db.add(row)
    row.invoice_number = payload.invoice_number
    row.invoice_date = payload.invoice_date
    row.items = items
    row.source = payload.source
    db.commit()
    db.refresh(row)
    return row


@router.get("/{shipment_id}/invoice", response_model=InvoiceOut)
def get_invoice(
    shipment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    row = (
        db.query(ShipmentInvoice)
        .filter(ShipmentInvoice.shipment_id == shipment_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="No invoice for this shipment")
    return row
