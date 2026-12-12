"""
Database glue for the invoice comparison: load a shipment's invoice and
compare it with a scan's saved detections (YOLO, plus Model 2 when it ran).
"""
from typing import Any, Dict, Iterable, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import ShipmentInvoice
from app.schemas.invoice import InvoiceComparisonOut, InvoiceIn
from app.services.cargo_run_store import run_as_dict
from app.services.detection_merge import cargo_to_items, merge_detections, yolo_to_items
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
    cargo_run: Any = None,
) -> InvoiceComparisonOut:
    """
    YOLO (Model 1) detections, plus Model 2's when a completed run is given
    (a dict from run_cargo_detection or a CargoModelRun row). A failed or
    missing Model 2 run means YOLO only, exactly as before.
    """
    sources = ["YOLO"]
    lists = [yolo_to_items(detections, settings.invoice_yolo_min_confidence)]
    extra_checkable = None
    run: Optional[Dict[str, Any]] = run_as_dict(cargo_run)
    if run and run.get("status") == "completed":
        sources.append("CARGO_MODEL")
        lists.append(cargo_to_items(
            run.get("detections") or [], settings.invoice_cargo_min_confidence, run["model_name"],
        ))
        extra_checkable = run.get("categories") or []
    result = compare_invoice(
        invoice,
        merge_detections(*lists),
        detection_sources=sources,
        declared_weight_kg=declared_weight_kg,
        weight_tolerance=settings.invoice_weight_tolerance,
        extra_checkable=extra_checkable,
    )
    if run and run.get("status") != "completed":
        result.notes.append(
            f"Model 2 ({run.get('model_name')}) did not run on this scan: "
            f"{run.get('error') or 'unknown error'}. Only YOLO was used."
        )
    return result


_FETCH = object()


def comparison_for_scan(db: Session, shipment, detections, cargo_run: Any = None,
                        invoice: Any = _FETCH) -> Optional[InvoiceComparisonOut]:
    """
    Comparison for the scan response. None when the shipment has no invoice.
    Never raises: a failure here must not break the upload or results call.
    `invoice`: the shipment's invoice row (or None) if already loaded.
    """
    if shipment is None:
        return None
    try:
        row = get_invoice(db, shipment.id) if invoice is _FETCH else invoice
        if row is None:
            return None
        return compare_scan_with_invoice(
            invoice_from_row(row), detections, shipment.declared_weight_kg, cargo_run
        )
    except Exception as exc:  # noqa: BLE001 - extra info only
        return InvoiceComparisonOut(status="failed", notes=[f"Invoice comparison failed: {exc}"])
