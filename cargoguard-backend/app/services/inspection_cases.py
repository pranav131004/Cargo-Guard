"""
Inspection cases: one per shipment (the shipment IS the inspection case).

The stage of a case is derived from the existing combined inspection report
(build_inspection_report), so the lifecycle rules and the SAFE / SUSPICIOUS /
MANUAL_INSPECTION assessment live in ONE place. This module only maps the
report onto a workflow stage and adds nothing to the risk logic.

Stages:
  INVOICE_PENDING         no invoice and no origin scan yet
  REFERENCE_SCAN_PENDING  invoice present, no origin (baseline) scan yet
  FINAL_SCAN_PENDING      origin scan done, no sensor reading since
  IN_TRANSIT              origin scan done, sensor readings arriving since
  DECISION_PENDING        destination scan done, assessment SAFE, no decision
  MANUAL_REVIEW_REQUIRED  destination scan done, assessment SUSPICIOUS or
                          MANUAL_INSPECTION, no decision yet
  COMPLETED               officer decision recorded after the destination scan

Shipments without any completed scan are summarised without building the
full report (nothing to assess yet), which keeps list requests cheap.
"""
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy.orm import Session

from app.models.models import (
    Container,
    ContainerShipment,
    InspectionHistory,
    Scan,
    Shipment,
    ShipmentInvoice,
)
from app.services.inspection_report import (
    STATUS_ARRIVED,
    STATUS_BASELINE_DONE,
    STATUS_DECIDED,
    STATUS_IN_TRANSIT,
    STATUS_REGISTERED,
    BatchReportLookup,
    build_inspection_report,
)
from app.services.inspection_stages import STAGE_BASELINE, STAGE_DESTINATION

INVOICE_PENDING = "INVOICE_PENDING"
REFERENCE_SCAN_PENDING = "REFERENCE_SCAN_PENDING"
FINAL_SCAN_PENDING = "FINAL_SCAN_PENDING"
IN_TRANSIT = "IN_TRANSIT"
DECISION_PENDING = "DECISION_PENDING"
MANUAL_REVIEW_REQUIRED = "MANUAL_REVIEW_REQUIRED"
COMPLETED = "COMPLETED"

CASE_STAGES = (
    INVOICE_PENDING,
    REFERENCE_SCAN_PENDING,
    FINAL_SCAN_PENDING,
    IN_TRANSIT,
    DECISION_PENDING,
    MANUAL_REVIEW_REQUIRED,
    COMPLETED,
)


def case_stage(lifecycle_status: str, has_invoice: bool, verdict: Optional[str]) -> str:
    """Workflow stage from the report's lifecycle status and assessment."""
    if lifecycle_status == STATUS_DECIDED:
        return COMPLETED
    if lifecycle_status == STATUS_ARRIVED:
        return DECISION_PENDING if verdict == "SAFE" else MANUAL_REVIEW_REQUIRED
    if lifecycle_status == STATUS_IN_TRANSIT:
        return IN_TRANSIT
    if lifecycle_status == STATUS_BASELINE_DONE:
        return FINAL_SCAN_PENDING
    return REFERENCE_SCAN_PENDING if has_invoice else INVOICE_PENDING


def _container_dict(container: Optional[Container]) -> Optional[Dict[str, Any]]:
    if container is None:
        return None
    return {"id": container.id, "container_number": container.container_number}


def _decision_dict(entry: Optional[InspectionHistory]) -> Optional[Dict[str, Any]]:
    if entry is None:
        return None
    return {"decision": entry.decision, "notes": entry.notes, "decided_at": entry.decided_at}


def summarize_cases(db: Session, shipments: Iterable[Shipment]) -> List[Dict[str, Any]]:
    """Case summaries for the given shipments (same order)."""
    shipments = list(shipments)
    if not shipments:
        return []
    ids = [s.id for s in shipments]

    # Batched look-ups shared by every case
    invoiced = {
        row[0] for row in db.query(ShipmentInvoice.shipment_id)
        .filter(ShipmentInvoice.shipment_id.in_(ids)).all()
    }
    scanned = {
        row[0] for row in db.query(Scan.shipment_id)
        .filter(
            Scan.shipment_id.in_(ids),
            Scan.status == "completed",
            Scan.inspection_stage.in_([STAGE_BASELINE, STAGE_DESTINATION]),
        ).all()
    }
    latest_decision: Dict[Any, InspectionHistory] = {}
    for entry in (
        db.query(InspectionHistory)
        .filter(InspectionHistory.shipment_id.in_(ids))
        .order_by(InspectionHistory.decided_at.desc())
        .all()
    ):
        latest_decision.setdefault(entry.shipment_id, entry)

    # Container of a shipment without scans: active assignment, else latest
    assignments: Dict[Any, ContainerShipment] = {}
    for a in (
        db.query(ContainerShipment)
        .filter(ContainerShipment.shipment_id.in_(ids))
        .order_by(ContainerShipment.assigned_at.desc())
        .all()
    ):
        current = assignments.get(a.shipment_id)
        is_active = a.released_at is None and a.assignment_status == "active"
        if current is None or (is_active and not (current.released_at is None
                                                   and current.assignment_status == "active")):
            assignments[a.shipment_id] = a
    container_ids = {a.container_id for a in assignments.values()}
    containers = {
        c.id: c for c in db.query(Container).filter(Container.id.in_(container_ids)).all()
    } if container_ids else {}

    cases = []
    # Reports for every scanned shipment from one set of batched queries
    lookup = BatchReportLookup(db, [s for s in shipments if s.id in scanned])

    for shipment in shipments:
        has_invoice = shipment.id in invoiced
        assignment = assignments.get(shipment.id)
        active = bool(assignment and assignment.released_at is None
                      and assignment.assignment_status == "active")
        base = {
            "shipment_id": shipment.id,
            "shipment_ref": shipment.shipment_ref,
            "declared_contents": shipment.declared_contents,
            "created_at": shipment.created_at,
            "has_invoice": has_invoice,
            "assignment_active": active,
            "latest_decision": _decision_dict(latest_decision.get(shipment.id)),
        }

        if shipment.id not in scanned:
            container = containers.get(assignment.container_id) if assignment else None
            cases.append({
                **base,
                "container": _container_dict(container),
                "lifecycle_status": STATUS_REGISTERED,
                "stage": case_stage(STATUS_REGISTERED, has_invoice, None),
                "baseline_scan": None,
                "destination_scan": None,
                "verdict": None,
                "assessment_stage": None,
                "transit_event_count": 0,
                "transit_reading_count": 0,
            })
            continue

        report = build_inspection_report(db, shipment, lookup)
        assessment = report["assessment"]
        verdict = assessment.get("verdict")

        def scan_info(section):
            if not section:
                return None
            scan = section["scan"]
            return {"scan_id": scan.id, "uploaded_at": scan.uploaded_at,
                    "scan_verdict": section.get("scan_verdict")}

        container = report["container"]
        cases.append({
            **base,
            "container": (
                {"id": container["id"], "container_number": container["container_number"]}
                if container else None
            ),
            "lifecycle_status": report["lifecycle_status"],
            "stage": case_stage(report["lifecycle_status"], has_invoice, verdict),
            "baseline_scan": scan_info(report["baseline"]),
            "destination_scan": scan_info(report["destination"]),
            "verdict": verdict,
            "assessment_stage": assessment.get("assessment_stage"),
            "transit_event_count": sum(1 for e in report["sensors"]["events"] if e["in_transit_window"]),
            "transit_reading_count": report["sensors"]["reading_count"],
        })
    return cases


def list_cases(db: Session) -> List[Dict[str, Any]]:
    shipments = db.query(Shipment).order_by(Shipment.created_at.desc()).all()
    return summarize_cases(db, shipments)
