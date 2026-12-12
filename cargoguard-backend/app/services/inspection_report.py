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

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, defer

from app.core.config import settings
from app.models.models import (
    CargoModelRun,
    Container,
    ContainerShipment,
    Detection,
    InspectionHistory,
    IoTDevice,
    RiskAssessment,
    Scan,
    ScanComparison,
    SensorEvent,
    SensorReading,
    Shipment,
    ShipmentInvoice,
)
from app.services.detection_diff import DIFF_NOTE, compute_detection_diff
from app.services.inspection_stages import (
    STAGE_BASELINE,
    STAGE_DESTINATION,
    find_baseline_scan,
    resolve_container_id,
)
from app.services.cargo_run_store import get_cargo_run
from app.services.invoice_store import comparison_for_scan, get_invoice
from app.services.lifecycle_risk import LifecycleEvidence, assess_lifecycle
from app.services.risk_engine import decide_verdict
from app.services.scan_comparison_service import latest_comparison, to_out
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


def _scan_section(lookup: "ReportLookup", scan: Optional[Scan], shipment: Shipment) -> Optional[Dict[str, Any]]:
    if scan is None:
        return None
    detections = lookup.detections(scan.id)
    risk = lookup.risk(scan.id)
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
        "ssim_comparison": lookup.ssim(scan.id),
        "invoice_comparison": comparison_for_scan(
            lookup.db, shipment, detections, lookup.cargo_run(scan.id),
            invoice=lookup.invoice(shipment.id),
        ),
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


class ReportLookup:
    """
    Everything build_inspection_report reads, one query per look-up.
    Used for a single shipment (GET /shipments/{id}/inspection-report).
    """

    def __init__(self, db: Session):
        self.db = db

    def baseline(self, shipment_id) -> Optional[Scan]:
        return find_baseline_scan(self.db, shipment_id)

    def destination(self, shipment_id) -> Optional[Scan]:
        return latest_destination_scan(self.db, shipment_id)

    def invoice(self, shipment_id):
        return get_invoice(self.db, shipment_id)

    def container(self, shipment_id) -> Optional[Container]:
        container_id = resolve_container_id(self.db, shipment_id)
        if container_id is None:
            return None
        return self.db.query(Container).filter(Container.id == container_id).first()

    def detections(self, scan_id) -> List[Detection]:
        return self.db.query(Detection).filter(Detection.scan_id == scan_id).all()

    def risk(self, scan_id) -> Optional[RiskAssessment]:
        return (
            self.db.query(RiskAssessment)
            .filter(RiskAssessment.scan_id == scan_id)
            .order_by(RiskAssessment.created_at.desc())
            .first()
        )

    def ssim(self, scan_id):
        return latest_comparison(self.db, scan_id)

    def cargo_run(self, scan_id):
        return get_cargo_run(self.db, scan_id)

    def reading_counts(self, shipment_id, start, end) -> Dict[str, int]:
        return reading_counts_in_window(self.db, shipment_id, start, end)

    def has_readings_since(self, shipment_id, start) -> bool:
        return has_readings_since(self.db, shipment_id, start)

    def events(self, shipment_id) -> List[SensorEvent]:
        return (
            self.db.query(SensorEvent)
            .options(*_EVENT_LIST_OPTIONS)
            .filter(SensorEvent.shipment_id == shipment_id)
            .order_by(SensorEvent.started_at.asc())
            .all()
        )

    def acknowledgements(self, event_ids):
        return acknowledgements_for(self.db, event_ids)

    def decisions(self, shipment_id) -> List[InspectionHistory]:
        return (
            self.db.query(InspectionHistory)
            .filter(InspectionHistory.shipment_id == shipment_id)
            .order_by(InspectionHistory.decided_at.desc())
            .all()
        )

    def has_device(self, container_id) -> bool:
        return self.db.query(IoTDevice).filter(IoTDevice.container_id == container_id).first() is not None


# Events are listed without their supporting-reading evidence (reading_ids,
# readings): a long event can hold tens of thousands of ids, and lists and
# reports never show them. GET /sensor-events/{id} still returns them.
_EVENT_LIST_OPTIONS = (defer(SensorEvent.reading_ids), defer(SensorEvent.readings))


def _newest(rows, attr):
    """Row with the largest attr (None sorts first), like ORDER BY attr DESC LIMIT 1."""
    rows = [r for r in rows if getattr(r, attr) is not None] or rows
    return max(rows, key=lambda r: getattr(r, attr)) if rows else None


class BatchReportLookup(ReportLookup):
    """
    The same look-ups for many shipments, read with a fixed number of
    queries (about 14) instead of about 26 per shipment. Used for case
    lists (dashboard, inspection cases, container status): over an internet
    link each query is a round trip, so per-shipment queries made those
    pages take tens of seconds and hold a database connection meanwhile.
    Anything not prefetched falls back to the single-shipment query.
    """

    def __init__(self, db: Session, shipments):
        super().__init__(db)
        ids = [s.id for s in shipments]
        self._ids = set(ids)
        if not ids:
            self._scans = {}
            return

        scans = (
            db.query(Scan)
            .filter(Scan.shipment_id.in_(ids), Scan.status == "completed",
                    Scan.inspection_stage.in_([STAGE_BASELINE, STAGE_DESTINATION]))
            .order_by(Scan.uploaded_at.asc())
            .all()
        )
        self._baseline: Dict[Any, Scan] = {}
        self._destination: Dict[Any, Scan] = {}
        for sc in scans:  # ascending: first baseline, last destination
            if sc.inspection_stage == STAGE_BASELINE:
                self._baseline.setdefault(sc.shipment_id, sc)
            else:
                self._destination[sc.shipment_id] = sc
        scan_ids = [sc.id for sc in list(self._baseline.values()) + list(self._destination.values())]
        self._scans = set(scan_ids)

        self._invoice = {}
        for row in db.query(ShipmentInvoice).filter(ShipmentInvoice.shipment_id.in_(ids)).all():
            self._invoice.setdefault(row.shipment_id, row)

        # Container: active assignment (newest), else newest assignment
        links: Dict[Any, List[ContainerShipment]] = {}
        for a in db.query(ContainerShipment).filter(ContainerShipment.shipment_id.in_(ids)).all():
            links.setdefault(a.shipment_id, []).append(a)
        chosen = {}
        for sid, rows in links.items():
            active = [a for a in rows if a.released_at is None and a.assignment_status == "active"]
            pick = _newest(active, "assigned_at") or _newest(rows, "assigned_at")
            chosen[sid] = pick.container_id if pick else None
        container_ids = {c for c in chosen.values() if c is not None}
        containers = {
            c.id: c for c in db.query(Container).filter(Container.id.in_(container_ids)).all()
        } if container_ids else {}
        self._container = {sid: containers.get(cid) for sid, cid in chosen.items()}
        self._device_containers = {
            row[0] for row in db.query(IoTDevice.container_id)
            .filter(IoTDevice.container_id.in_(container_ids)).all()
        } if container_ids else set()

        self._detections: Dict[Any, List[Detection]] = {i: [] for i in scan_ids}
        self._risk: Dict[Any, RiskAssessment] = {}
        self._ssim: Dict[Any, Any] = {}
        self._cargo: Dict[Any, Any] = {}
        if scan_ids:
            for d in db.query(Detection).filter(Detection.scan_id.in_(scan_ids)).all():
                self._detections[d.scan_id].append(d)
            risks: Dict[Any, List[RiskAssessment]] = {}
            for r in db.query(RiskAssessment).filter(RiskAssessment.scan_id.in_(scan_ids)).all():
                risks.setdefault(r.scan_id, []).append(r)
            self._risk = {k: _newest(v, "created_at") for k, v in risks.items()}
            comps: Dict[Any, List[ScanComparison]] = {}
            for c in db.query(ScanComparison).filter(ScanComparison.scan_id.in_(scan_ids)).all():
                comps.setdefault(c.scan_id, []).append(c)
            self._ssim = {k: to_out(_newest(v, "created_at")) for k, v in comps.items()}
            try:  # like get_cargo_run: a missing table or DB error means "no run"
                with db.begin_nested():
                    for run in db.query(CargoModelRun).filter(CargoModelRun.scan_id.in_(scan_ids)).all():
                        self._cargo.setdefault(run.scan_id, run)
            except Exception:  # noqa: BLE001
                self._cargo = {}

        # Sensor readings: counts per shipment and source inside each
        # shipment's own transit window, counted by the database
        self._windows = {}
        for sid in ids:
            b, d = self._baseline.get(sid), self._destination.get(sid)
            self._windows[sid] = (b.uploaded_at if b else None, d.uploaded_at if d else None)
        self._counts: Dict[Any, Dict[str, int]] = {sid: {} for sid in ids}
        conditions = []
        for sid, (start, end) in self._windows.items():
            parts = [SensorReading.shipment_id == sid]
            if start is not None:
                parts.append(SensorReading.recorded_at >= start)
            if end is not None:
                parts.append(SensorReading.recorded_at <= end)
            conditions.append(and_(*parts))
        for sid, source, count in (
            db.query(SensorReading.shipment_id, SensorReading.data_source, func.count(SensorReading.id))
            .filter(or_(*conditions))
            .group_by(SensorReading.shipment_id, SensorReading.data_source)
            .all()
        ):
            key = source or "unknown"
            self._counts[sid][key] = self._counts[sid].get(key, 0) + int(count)
        since = [and_(SensorReading.shipment_id == sid, SensorReading.recorded_at >= start)
                 for sid, (start, _end) in self._windows.items() if start is not None]
        self._since = {
            row[0] for row in db.query(SensorReading.shipment_id)
            .filter(or_(*since)).group_by(SensorReading.shipment_id).all()
        } if since else set()

        self._events: Dict[Any, List[SensorEvent]] = {sid: [] for sid in ids}
        for e in (db.query(SensorEvent).options(*_EVENT_LIST_OPTIONS)
                  .filter(SensorEvent.shipment_id.in_(ids))
                  .order_by(SensorEvent.started_at.asc()).all()):
            self._events[e.shipment_id].append(e)
        self._acks = acknowledgements_for(db, [e.id for rows in self._events.values() for e in rows])

        self._decisions: Dict[Any, List[InspectionHistory]] = {sid: [] for sid in ids}
        for h in (db.query(InspectionHistory).filter(InspectionHistory.shipment_id.in_(ids))
                  .order_by(InspectionHistory.decided_at.desc()).all()):
            self._decisions[h.shipment_id].append(h)

    def baseline(self, shipment_id):
        return self._baseline.get(shipment_id) if shipment_id in self._ids else super().baseline(shipment_id)

    def destination(self, shipment_id):
        return self._destination.get(shipment_id) if shipment_id in self._ids else super().destination(shipment_id)

    def invoice(self, shipment_id):
        return self._invoice.get(shipment_id) if shipment_id in self._ids else super().invoice(shipment_id)

    def container(self, shipment_id):
        return self._container.get(shipment_id) if shipment_id in self._ids else super().container(shipment_id)

    def detections(self, scan_id):
        return list(self._detections[scan_id]) if scan_id in self._scans else super().detections(scan_id)

    def risk(self, scan_id):
        return self._risk.get(scan_id) if scan_id in self._scans else super().risk(scan_id)

    def ssim(self, scan_id):
        return self._ssim.get(scan_id) if scan_id in self._scans else super().ssim(scan_id)

    def cargo_run(self, scan_id):
        return self._cargo.get(scan_id) if scan_id in self._scans else super().cargo_run(scan_id)

    def reading_counts(self, shipment_id, start, end):
        if self._windows.get(shipment_id) == (start, end):
            return dict(self._counts[shipment_id])
        return super().reading_counts(shipment_id, start, end)

    def has_readings_since(self, shipment_id, start):
        if shipment_id in self._ids and start is not None and self._windows[shipment_id][0] == start:
            return shipment_id in self._since
        return super().has_readings_since(shipment_id, start)

    def events(self, shipment_id):
        return list(self._events[shipment_id]) if shipment_id in self._ids else super().events(shipment_id)

    def acknowledgements(self, event_ids):
        ids = set(event_ids)
        if ids <= set(self._acks):
            return {i: self._acks[i] for i in ids}
        return super().acknowledgements(event_ids)

    def decisions(self, shipment_id):
        return list(self._decisions[shipment_id]) if shipment_id in self._ids else super().decisions(shipment_id)

    def has_device(self, container_id):
        if container_id in {c.id for c in self._container.values() if c is not None}:
            return container_id in self._device_containers
        return super().has_device(container_id)


def build_inspection_report(db: Session, shipment: Shipment,
                            lookup: Optional[ReportLookup] = None) -> Dict[str, Any]:
    lookup = lookup or ReportLookup(db)
    baseline = lookup.baseline(shipment.id)
    destination = lookup.destination(shipment.id)
    invoice = lookup.invoice(shipment.id)

    container = lookup.container(shipment.id)

    base_section = _scan_section(lookup, baseline, shipment)
    dest_section = _scan_section(lookup, destination, shipment)
    current_section = dest_section or base_section

    # Detection difference
    diff_rows: List[Dict[str, Any]] = []
    if base_section and dest_section:
        diff_rows = compute_detection_diff(base_section["detections"], dest_section["detections"])

    # Transit window and sensors
    start = baseline.uploaded_at if baseline else None
    end = destination.uploaded_at if destination else None
    sources = lookup.reading_counts(shipment.id, start, end)
    window_reading_count = sum(sources.values())
    after_baseline = lookup.has_readings_since(shipment.id, start) if baseline else False

    events = lookup.events(shipment.id)
    acks = lookup.acknowledgements([e.id for e in events])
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

    decisions = lookup.decisions(shipment.id)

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
        has_registered_device=container is not None and lookup.has_device(container.id),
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
