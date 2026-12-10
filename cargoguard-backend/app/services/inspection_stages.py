"""
Shipment lifecycle stages for X-ray scans.

A scan can be marked as one of two inspection stages:
  BASELINE_INSPECTION    - first X-ray, taken when the cargo is packed
  DESTINATION_INSPECTION - X-ray taken when the container arrives

IN_TRANSIT_MONITORING is not a scan. It is the time between the baseline
scan and the destination scan, covered by the shipment's sensor readings.

A scan without a stage (inspection_stage = NULL) behaves exactly as before
this feature was added.

Every lookup here is filtered by shipment_id, so a scan is never compared
with a scan of another shipment.
"""
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.models.models import ContainerShipment, Scan

STAGE_BASELINE = "BASELINE_INSPECTION"
STAGE_DESTINATION = "DESTINATION_INSPECTION"
SCAN_STAGES = (STAGE_BASELINE, STAGE_DESTINATION)


class InvalidStageError(ValueError):
    pass


class ContainerNotLinkedError(ValueError):
    pass


def normalize_stage(value: Optional[str]) -> Optional[str]:
    """
    "" or None -> None (old behaviour). Otherwise one of SCAN_STAGES
    (case and surrounding spaces are ignored). Anything else -> InvalidStageError.
    """
    if value is None:
        return None
    cleaned = value.strip().upper()
    if not cleaned:
        return None
    if cleaned not in SCAN_STAGES:
        raise InvalidStageError(
            f"inspection_stage must be one of {', '.join(SCAN_STAGES)} (or left empty)"
        )
    return cleaned


def find_baseline_scan(
    db: Session,
    shipment_id: uuid.UUID,
    exclude_scan_id: Optional[uuid.UUID] = None,
) -> Optional[Scan]:
    """
    The shipment's FIRST completed baseline scan (earliest upload).
    Later baseline scans never replace it as the SSIM reference.
    """
    query = db.query(Scan).filter(
        Scan.shipment_id == shipment_id,
        Scan.inspection_stage == STAGE_BASELINE,
        Scan.status == "completed",
    )
    if exclude_scan_id is not None:
        query = query.filter(Scan.id != exclude_scan_id)
    return query.order_by(Scan.uploaded_at.asc()).first()


def resolve_container_id(
    db: Session,
    shipment_id: uuid.UUID,
    requested_container_id: Optional[uuid.UUID] = None,
) -> Optional[uuid.UUID]:
    """
    Which container a new scan of this shipment belongs to.

    - If a container_id was sent, it must have been assigned to this
      shipment at some point (active or released), else ContainerNotLinkedError.
    - Otherwise: the shipment's active assignment, else its most recent
      assignment, else None (shipment never put in a container).
    """
    if requested_container_id is not None:
        link = (
            db.query(ContainerShipment)
            .filter(
                ContainerShipment.shipment_id == shipment_id,
                ContainerShipment.container_id == requested_container_id,
            )
            .first()
        )
        if link is None:
            raise ContainerNotLinkedError(
                "This container was never assigned to this shipment. "
                "Assign it first with POST /containers/{id}/assign."
            )
        return requested_container_id

    active = (
        db.query(ContainerShipment)
        .filter(
            ContainerShipment.shipment_id == shipment_id,
            ContainerShipment.released_at.is_(None),
            ContainerShipment.assignment_status == "active",
        )
        .order_by(ContainerShipment.assigned_at.desc())
        .first()
    )
    if active is not None:
        return active.container_id

    latest = (
        db.query(ContainerShipment)
        .filter(ContainerShipment.shipment_id == shipment_id)
        .order_by(ContainerShipment.assigned_at.desc())
        .first()
    )
    return latest.container_id if latest is not None else None
