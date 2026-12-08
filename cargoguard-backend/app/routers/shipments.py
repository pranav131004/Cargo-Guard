import os
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Officer, Shipment, ShipmentInvoice
from app.core.config import settings
from app.schemas.invoice import InvoiceIn, InvoiceOut, InvoiceUploadOut
from app.services.invoice_ai_adapter import (
    SUPPORTED_EXTENSIONS,
    InvoiceAINotAvailable,
    invoice_from_ai_result,
    run_invoice_ai,
)
from app.services.invoice_store import save_invoice
from app.services.storage_service import upload_file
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
    Save (or replace) the shipment's invoice as JSON. Items may use
    "item_name" (Gayatri's Invoice AI), "name" or "description", with
    optional quantity, unit, weight and weight_unit. Invalid JSON or an
    item without any name -> 422.
    """
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return save_invoice(db, shipment_id, payload)


@router.post("/{shipment_id}/invoice/upload", response_model=InvoiceUploadOut)
async def upload_invoice(
    shipment_id: uuid.UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Upload an invoice image or PDF. Gayatri's Invoice AI (PaddleOCR +
    Gemini) reads it; the extracted items are saved as the shipment's
    invoice (same storage as PUT /invoice) and her validation report is
    returned. The file is stored and its path saved in
    shipment.document_path.

    Invoice validation warnings are information for the officer only;
    they never change any scan's risk score or verdict.
    """
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext or 'none'}'. Use one of: "
                   + ", ".join(sorted(SUPPORTED_EXTENSIONS)),
        )
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Invoice file is empty")
    if len(data) > settings.invoice_upload_max_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Invoice file is larger than {settings.invoice_upload_max_mb} MB")

    # Run OCR + Gemini BEFORE storing anything, so a failure saves nothing.
    try:
        result = await run_in_threadpool(run_invoice_ai, data, ext)
    except InvoiceAINotAvailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=422, detail=f"Could not read invoice: {exc}")
    except Exception as exc:  # Gemini / OCR failure
        raise HTTPException(status_code=502, detail=f"Invoice AI failed: {exc}")

    invoice_in, item_warnings = invoice_from_ai_result(result)

    storage_path = upload_file(
        data, f"invoice-{uuid.uuid4()}{ext}",
        content_type=file.content_type or "application/octet-stream",
    )
    shipment.document_path = storage_path
    row = save_invoice(db, shipment_id, invoice_in)

    return InvoiceUploadOut(
        invoice=row,
        document_path=storage_path,
        item_warnings=item_warnings,
        extraction=result,
    )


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
