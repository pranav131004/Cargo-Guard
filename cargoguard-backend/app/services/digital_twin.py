"""
Live view of a container's Digital Twin, added to
GET /containers/{id}/digital-twin next to the stored twin fields.

Everything here is read from existing tables (containers, iot_devices,
container_shipments, sensor_readings, sensor_events); nothing is written.

Device status (per device, from iot_devices.last_seen_at)
  ONLINE   seen within DEVICE_ONLINE_SECONDS   (default 60 s)
  STALE    seen within DEVICE_OFFLINE_SECONDS  (default 300 s)
  OFFLINE  seen longer ago, or never
Container device_status: the best status of its devices, or NO_DEVICE.

Sensor data status (from the latest stored reading)
  AVAILABLE    latest reading within DEVICE_ONLINE_SECONDS
  STALE        within DEVICE_OFFLINE_SECONDS
  UNAVAILABLE  older than that
  NO_DATA      a device is registered but no reading was ever stored
  NO_DEVICE    no device and no readings
Old or missing data is reported as such, never as normal readings.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import (
    ContainerShipment,
    IoTDevice,
    SensorEvent,
    SensorReading,
    Shipment,
)
from app.services.sensor_event_store import acknowledgements_for, review_status

ONLINE, STALE, OFFLINE, NO_DEVICE = "ONLINE", "STALE", "OFFLINE", "NO_DEVICE"
AVAILABLE, UNAVAILABLE, NO_DATA = "AVAILABLE", "UNAVAILABLE", "NO_DATA"
_RANK = {ONLINE: 0, STALE: 1, OFFLINE: 2}


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _num(value: Any) -> Optional[float]:
    return None if value is None else float(value)


def age_seconds(value: Optional[datetime], now: datetime) -> Optional[float]:
    value = _aware(value)
    return None if value is None else max(0.0, (now - value).total_seconds())


def freshness(value: Optional[datetime], now: datetime) -> str:
    """ONLINE / STALE / OFFLINE for a last-seen (or last-reading) time."""
    age = age_seconds(value, now)
    if age is None:
        return OFFLINE
    if age <= settings.device_online_seconds:
        return ONLINE
    if age <= settings.device_offline_seconds:
        return STALE
    return OFFLINE


def missing_sensors(reading: SensorReading) -> List[str]:
    checks = {
        "temperature": reading.temperature_c,
        "humidity": reading.humidity_percent,
        "door_status": reading.door_open,
        "gps_position": reading.latitude if reading.longitude is not None else None,
        "accelerometer": reading.accel_x,
        "gyroscope": reading.gyro_x,
        "vibration": reading.vibration_level,
        "tilt": reading.tilt,
    }
    return [name for name, value in checks.items() if value is None]


def _door(value: Optional[bool]) -> str:
    return "UNKNOWN" if value is None else ("OPEN" if value else "CLOSED")


def reading_view(r: SensorReading) -> Dict[str, Any]:
    return {
        "id": str(r.id),
        "recorded_at": r.recorded_at,
        "device_id": r.device_id,
        "shipment_id": str(r.shipment_id) if r.shipment_id else None,
        "temperature_c": _num(r.temperature_c),
        "humidity_percent": _num(r.humidity_percent),
        "door_status": _door(r.door_open),
        "accelerometer": {"x": _num(r.accel_x), "y": _num(r.accel_y),
                          "z": _num(r.accel_z), "unit": "m/s^2"},
        "gyroscope": {"x": _num(r.gyro_x), "y": _num(r.gyro_y),
                      "z": _num(r.gyro_z), "unit": "deg/s"},
        "vibration_level": _num(r.vibration_level),
        "tilt": _num(r.tilt),
        "gps_valid": r.gps_valid,
        "latitude": _num(r.latitude),
        "longitude": _num(r.longitude),
        "data_source": r.data_source,
        "data_quality": r.data_quality,
        "missing_sensors": missing_sensors(r),
    }


def build_live_view(db: Session, container, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)

    # Active shipment
    assignment = (
        db.query(ContainerShipment)
        .filter(
            ContainerShipment.container_id == container.id,
            ContainerShipment.released_at.is_(None),
            ContainerShipment.assignment_status == "active",
        )
        .order_by(ContainerShipment.assigned_at.desc())
        .first()
    )
    active_shipment = None
    if assignment is not None:
        shipment = db.query(Shipment).filter(Shipment.id == assignment.shipment_id).first()
        active_shipment = {
            "id": str(assignment.shipment_id),
            "shipment_ref": shipment.shipment_ref if shipment else None,
            "assigned_at": assignment.assigned_at,
        }

    # Devices
    devices = db.query(IoTDevice).filter(IoTDevice.container_id == container.id).all()
    device_rows = [{
        "device_id": d.device_id,
        "device_type": d.device_type,
        "status": freshness(d.last_seen_at, now),
        "last_seen_at": d.last_seen_at,
        "seconds_since_seen": age_seconds(d.last_seen_at, now),
    } for d in devices]
    device_status = (
        min((d["status"] for d in device_rows), key=_RANK.get) if device_rows else NO_DEVICE
    )

    # Latest reading and last valid GPS position
    latest = (
        db.query(SensorReading)
        .filter(SensorReading.container_id == container.id)
        .order_by(SensorReading.recorded_at.desc())
        .first()
    )
    last_fix = (
        db.query(SensorReading)
        .filter(
            SensorReading.container_id == container.id,
            SensorReading.latitude.isnot(None),
            SensorReading.longitude.isnot(None),
        )
        .order_by(SensorReading.recorded_at.desc())
        .first()
    )
    if container.current_latitude is not None and container.current_longitude is not None:
        last_location = {
            "latitude": _num(container.current_latitude),
            "longitude": _num(container.current_longitude),
            "recorded_at": last_fix.recorded_at if last_fix else None,
        }
    else:
        last_location = None

    # Sensor data availability
    if latest is None:
        data_status = NO_DATA if devices else NO_DEVICE
        data_message = (
            "A sensor device is registered but no reading has been stored."
            if devices else "No sensor device is registered for this container."
        )
    else:
        fresh = freshness(latest.recorded_at, now)
        data_status = {ONLINE: AVAILABLE, STALE: STALE, OFFLINE: UNAVAILABLE}[fresh]
        age = age_seconds(latest.recorded_at, now)
        data_message = {
            AVAILABLE: "Latest sensor reading is current.",
            STALE: f"No new reading for {age:.0f} s: showing the last values received.",
            UNAVAILABLE: f"No new reading for {age:.0f} s: these values are old, "
                         "current sensor data is unavailable.",
        }[data_status]

    # Recent events for this container
    events = (
        db.query(SensorEvent)
        .filter(SensorEvent.container_id == container.id)
        .order_by(SensorEvent.started_at.desc())
        .limit(max(1, settings.digital_twin_recent_events))
        .all()
    )
    acks = acknowledgements_for(db, [e.id for e in events])
    recent_events = [{
        "id": str(e.id),
        "event_type": e.event_type,
        "severity": e.severity,
        "started_at": e.started_at,
        "ended_at": e.ended_at,
        "message": e.message,
        "peak_value": _num(e.peak_value),
        "shipment_id": str(e.shipment_id) if e.shipment_id else None,
        "review_status": review_status(acks.get(e.id, [])),
    } for e in events]

    view = reading_view(latest) if latest is not None else None
    return {
        "active_shipment": active_shipment,
        "device_status": device_status,
        "devices": device_rows,
        "latest_reading": view,
        # convenience copies of the latest values (empty when no reading)
        "temperature_c": view["temperature_c"] if view else None,
        "humidity_percent": view["humidity_percent"] if view else None,
        "door_status": view["door_status"] if view else "UNKNOWN",
        "accelerometer": view["accelerometer"] if view else None,
        "gyroscope": view["gyroscope"] if view else None,
        "vibration_level": view["vibration_level"] if view else None,
        "tilt": view["tilt"] if view else None,
        "gps_valid": view["gps_valid"] if view else None,
        "last_known_location": last_location,
        "last_sensor_update": latest.recorded_at if latest else None,
        "sensor_data_status": data_status,
        "sensor_data_message": data_message,
        "recent_events": recent_events,
        "status_thresholds": {
            "online_seconds": settings.device_online_seconds,
            "offline_seconds": settings.device_offline_seconds,
        },
    }
