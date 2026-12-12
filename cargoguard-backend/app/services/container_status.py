"""
Live status for a LIST of containers (GET /containers?include_status=true).

Same rules as the Digital Twin (services/digital_twin.py: freshness,
ONLINE / STALE / OFFLINE / NO_DEVICE, last valid GPS position), but with
batched queries so a list of N containers does not cost N twin requests.
The inspection stage of each container's active shipment comes from
services/inspection_cases.py (one report per active shipment).
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.models import (
    Container,
    ContainerShipment,
    IoTDevice,
    SensorReading,
    Shipment,
)
from app.services.digital_twin import (
    AVAILABLE,
    NO_DATA,
    NO_DEVICE,
    OFFLINE,
    ONLINE,
    STALE,
    UNAVAILABLE,
    _RANK,
    _num,
    age_seconds,
    freshness,
)
from app.services.inspection_cases import summarize_cases


def _latest_per_container(db: Session, container_ids, *conditions) -> Dict[Any, SensorReading]:
    """Newest reading per container (optionally only rows matching conditions)."""
    newest = (
        db.query(SensorReading.container_id, func.max(SensorReading.recorded_at).label("at"))
        .filter(SensorReading.container_id.in_(container_ids), *conditions)
        .group_by(SensorReading.container_id)
        .subquery()
    )
    rows = (
        db.query(SensorReading)
        .join(newest, (SensorReading.container_id == newest.c.container_id)
              & (SensorReading.recorded_at == newest.c.at))
        .all()
    )
    out: Dict[Any, SensorReading] = {}
    for r in rows:
        out.setdefault(r.container_id, r)
    return out


def container_statuses(
    db: Session, containers: List[Container], now: Optional[datetime] = None
) -> Dict[Any, Dict[str, Any]]:
    """{container_id: live status dict} for the given containers."""
    now = now or datetime.now(timezone.utc)
    ids = [c.id for c in containers]
    if not ids:
        return {}

    devices: Dict[Any, List[IoTDevice]] = {}
    for d in db.query(IoTDevice).filter(IoTDevice.container_id.in_(ids)).all():
        devices.setdefault(d.container_id, []).append(d)

    latest = _latest_per_container(db, ids)
    last_fix = _latest_per_container(
        db, ids, SensorReading.latitude.isnot(None), SensorReading.longitude.isnot(None)
    )

    active: Dict[Any, ContainerShipment] = {}
    for a in (
        db.query(ContainerShipment)
        .filter(
            ContainerShipment.container_id.in_(ids),
            ContainerShipment.released_at.is_(None),
            ContainerShipment.assignment_status == "active",
        )
        .order_by(ContainerShipment.assigned_at.desc())
        .all()
    ):
        active.setdefault(a.container_id, a)
    shipments = {
        s.id: s for s in db.query(Shipment)
        .filter(Shipment.id.in_([a.shipment_id for a in active.values()])).all()
    } if active else {}
    cases = {c["shipment_id"]: c for c in summarize_cases(db, shipments.values())}

    result: Dict[Any, Dict[str, Any]] = {}
    for c in containers:
        rows = [{
            "device_id": d.device_id,
            "device_type": d.device_type,
            "status": freshness(d.last_seen_at, now),
            "last_seen_at": d.last_seen_at,
            "seconds_since_seen": age_seconds(d.last_seen_at, now),
        } for d in devices.get(c.id, [])]
        device_status = min((r["status"] for r in rows), key=_RANK.get) if rows else NO_DEVICE

        reading = latest.get(c.id)
        if reading is None:
            data_status = NO_DATA if rows else NO_DEVICE
        else:
            data_status = {ONLINE: AVAILABLE, STALE: STALE, OFFLINE: UNAVAILABLE}[
                freshness(reading.recorded_at, now)
            ]

        fix = last_fix.get(c.id)
        if c.current_latitude is not None and c.current_longitude is not None:
            location = {
                "latitude": _num(c.current_latitude),
                "longitude": _num(c.current_longitude),
                "recorded_at": fix.recorded_at if fix else None,
                "data_source": fix.data_source if fix else None,
            }
        else:
            location = None

        assignment = active.get(c.id)
        shipment = shipments.get(assignment.shipment_id) if assignment else None
        case = cases.get(shipment.id) if shipment else None

        result[c.id] = {
            "device_status": device_status,
            "devices": rows,
            "sensor_data_status": data_status,
            "last_reading_at": reading.recorded_at if reading else None,
            "last_reading_source": reading.data_source if reading else None,
            "door_status": (
                None if reading is None or reading.door_open is None
                else ("OPEN" if reading.door_open else "CLOSED")
            ),
            "temperature_c": _num(reading.temperature_c) if reading else None,
            "humidity_percent": _num(reading.humidity_percent) if reading else None,
            "last_known_location": location,
            "active_shipment": (
                {"id": shipment.id, "shipment_ref": shipment.shipment_ref,
                 "assigned_at": assignment.assigned_at}
                if shipment else None
            ),
            "inspection_stage": case["stage"] if case else None,
            "verdict": case["verdict"] if case else None,
        }
    return result
