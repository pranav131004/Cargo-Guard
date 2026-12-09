"""
Database glue for the invoice comparison: load a shipment's invoice and
compare it with a scan's saved YOLO detections.
"""
from typing import Any, Iterable, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import ShipmentInvoice
from app.schemas.invoice import InvoiceComparisonOut, InvoiceIn
from app.services.detection_merge import merge_detections, yolo_to_items
from app.services.invoice_matching_service import compare_invoice


def get_invoice(db: Session, shipment_id) -> Optional[ShipmentInvoice]:
    row = db.query(ShipmentInvoice).filter(ShipmentInvoice.shipment_id == shipment_id).first()
    return row if isinstance(row, ShipmentInvoice) else None


def save_invoice(db: Session, shipment_id, payload: InvoiceIn) -> ShipmentInvoice:
    """Create or replace the shipment's invoice (one per shipment). Commits."""
    items = [i.model_dump(exclude_none=True) for i in payload.items]
    row = get_invoice(db, shipment_id)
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


def invoice_from_row(row: ShipmentInvoice) -> InvoiceIn:
    return InvoiceIn(
        invoice_number=row.invoice_number,
        invoice_date=row.invoice_date,
        items=row.items or [],
        source=row.source or "manual",
    )


def compare_scan_with_invoice(
    invoice: InvoiceIn,
    detections: Iterable[Any],
    declared_weight_kg=None,
) -> InvoiceComparisonOut:
    """Phase 1: YOLO is the only detection source."""
    items = merge_detections(
        yolo_to_items(detections, settings.invoice_yolo_min_confidence)
    )
    return compare_invoice(
        invoice,
        items,
        detection_sources=["YOLO"],
        declared_weight_kg=declared_weight_kg,
        weight_tolerance=settings.invoice_weight_tolerance,
    )


def comparison_for_scan(db: Session, shipment, detections) -> Optional[InvoiceComparisonOut]:
    """
    Comparison for the scan response. None when the shipment has no invoice.
    Never raises: a failure here must not break the upload or results call.
    """
    if shipment is None:
        return None
    try:
        row = get_invoice(db, shipment.id)
        if row is None:
            return None
        return compare_scan_with_invoice(
            invoice_from_row(row), detections, shipment.declared_weight_kg
        )
    except Exception as exc:  # noqa: BLE001 - extra info only
        return InvoiceComparisonOut(status="failed", notes=[f"Invoice comparison failed: {exc}"])
