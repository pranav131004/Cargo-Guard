"""
Shared sensor-reading ingestion, used by BOTH reading endpoints:
  POST /sensors/readings          (officer login)
  POST /sensors/device-readings   (ESP32, X-Device-Key)

The endpoints keep their own authentication, validation and error
responses; once a reading is validated they call:

  prepare_values(values)  -> cleans GPS, calculates vibration / tilt from raw
                             MPU6050 values, returns notes explaining any
                             value that was ignored or not calculated
  save_reading(...)       -> stores the reading and updates the container
                             position, the Digital Twin and the device's
                             last-seen time in ONE commit

GPS rules
---------
A position is used only if latitude AND longitude are both present, inside
-90..90 / -180..180, not exactly 0,0 (the "no fix" value of many GPS
modules), and the device did not say gps_valid = false. Otherwise the
reading is stored with latitude/longitude empty and gps_valid = false, and
the container keeps its LAST VALID position (it is never overwritten with
empty values). Readings from clients that do not send gps_valid keep it
empty when they have a valid position (unknown, as before).
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.models import DigitalTwinState, SensorReading
from app.services.sensor_imu import motion_from_accel

# sensor_readings columns that hold a sensor value
SENSOR_COLUMNS = (
    "temperature_c", "humidity_percent", "door_open", "latitude", "longitude",
    "vibration_level", "tilt",
    "accel_x", "accel_y", "accel_z", "gyro_x", "gyro_y", "gyro_z",
)


def clean_gps(
    gps_valid: Optional[bool], latitude: Optional[float], longitude: Optional[float]
) -> Tuple[Optional[bool], Optional[float], Optional[float], Optional[str]]:
    """(gps_valid, latitude, longitude, note) after applying the GPS rules."""
    if gps_valid is False:
        note = "GPS has no fix: position not used." if (
            latitude is not None or longitude is not None) else None
        return False, None, None, note
    if latitude is None and longitude is None:
        # Nothing sent. gps_valid=True with no position is not a valid fix.
        if gps_valid is True:
            return False, None, None, "GPS reported a fix but sent no position: position not used."
        return gps_valid, None, None, None
    if latitude is None or longitude is None:
        return False, None, None, "GPS sent only one coordinate: position not used."
    lat, lon = float(latitude), float(longitude)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return False, None, None, "GPS position out of range: position not used."
    if lat == 0 and lon == 0:
        return False, None, None, "GPS position 0,0 (no fix): position not used."
    return gps_valid, lat, lon, None


def prepare_values(values: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """
    Clean one reading's sensor values (column names as keys). Returns the
    values to store and notes. Ready-made vibration / tilt sent by older
    clients are kept as they are; otherwise they are calculated from
    accel_x / accel_y / accel_z when those are present.
    """
    out = dict(values)
    notes: List[str] = []

    gps_valid, lat, lon, note = clean_gps(
        out.get("gps_valid"), out.get("latitude"), out.get("longitude"))
    out["gps_valid"], out["latitude"], out["longitude"] = gps_valid, lat, lon
    if note:
        notes.append(note)

    if out.get("vibration_level") is None or out.get("tilt") is None:
        vibration, tilt, imu_notes = motion_from_accel(
            out.get("accel_x"), out.get("accel_y"), out.get("accel_z"))
        if out.get("vibration_level") is None:
            out["vibration_level"] = vibration
        if out.get("tilt") is None:
            out["tilt"] = tilt
        notes.extend(imu_notes)
    return out, notes


def has_position(values: Dict[str, Any]) -> bool:
    return values.get("latitude") is not None and values.get("longitude") is not None


def save_reading(
    db: Session,
    *,
    shipment_id,
    container=None,
    device=None,
    reading_fields: Dict[str, Any],
    now: Optional[datetime] = None,
) -> SensorReading:
    """
    Store one reading (already validated and passed through prepare_values)
    and, in the same commit:
      - container: position updated ONLY from a valid GPS position;
      - Digital Twin of the container: created if missing, linked to the
        shipment, door state, last update time;
      - device: marked online, last seen now.
    Rolls back and re-raises if the commit fails.
    """
    now = now or datetime.now(timezone.utc)
    reading = SensorReading(shipment_id=shipment_id, **reading_fields)
    db.add(reading)

    if container is not None:
        if has_position(reading_fields):
            container.current_latitude = reading_fields["latitude"]
            container.current_longitude = reading_fields["longitude"]
        container.updated_at = now

        twin = (
            db.query(DigitalTwinState)
            .filter(DigitalTwinState.container_id == container.id)
            .first()
        )
        if not twin:
            twin = DigitalTwinState(
                container_id=container.id,
                shipment_id=shipment_id,
                physical_status="unknown",
                cargo_layout={},
                inspection_status="pending",
                risk_level="unknown",
                last_updated_at=now,
            )
            db.add(twin)
        else:
            twin.shipment_id = shipment_id
            twin.last_updated_at = now

        door_open = reading_fields.get("door_open")
        if door_open is True:
            twin.physical_status = "door_open"
        elif door_open is False:
            twin.physical_status = "door_closed"

    if device is not None:
        device.connection_status = "online"
        device.last_seen_at = now

    try:
        db.commit()
        db.refresh(reading)
    except Exception:
        db.rollback()
        raise
    return reading
