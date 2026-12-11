"""
In-transit sensor event analysis (IN_TRANSIT_MONITORING).

Turns a shipment's stored sensor readings into events an officer can read:

  DOOR_OPEN          door went from closed/unknown to OPEN            -> ALERT
  TEMPERATURE_ALERT  temperature above or below the configured limits -> REVIEW
  HUMIDITY_ALERT     humidity above the configured limit             -> REVIEW
  HIGH_TILT          tilt above the configured limit                 -> REVIEW
  HIGH_VIBRATION     vibration above the configured limit            -> REVIEW
  DATA_GAP           no reading for longer than the configured gap   -> REVIEW
  LONG_STOP          container stayed in one place too long          -> REVIEW

Back-to-back readings outside a limit are merged into one event (with
start, end, peak value and the supporting readings), so one long problem
is one event.

Every event has an anchor_reading_id: the reading that started it. The
event store (sensor_event_store.py) uses event type + shipment + anchor
reading as a unique key, so analysing the same readings again never
creates a duplicate.

A sensor event is evidence, not proof of tampering: a door may be opened
for an authorised inspection, and a stop at a port is normal. Route /
geofence checks are not done because no planned route is stored.
"""
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from app.core.config import settings

ALERT = "ALERT"
REVIEW = "REVIEW"
OK = "OK"
NOT_AVAILABLE = "NOT_AVAILABLE"

DOOR_OPEN = "DOOR_OPEN"
TEMPERATURE_ALERT = "TEMPERATURE_ALERT"
HUMIDITY_ALERT = "HUMIDITY_ALERT"
HIGH_TILT = "HIGH_TILT"
HIGH_VIBRATION = "HIGH_VIBRATION"
DATA_GAP = "DATA_GAP"
LONG_STOP = "LONG_STOP"
EVENT_TYPES = (
    DOOR_OPEN, TEMPERATURE_ALERT, HUMIDITY_ALERT, HIGH_TILT,
    HIGH_VIBRATION, DATA_GAP, LONG_STOP,
)

# Supporting readings copied into one event (the ids list is never cut).
MAX_SNAPSHOT_READINGS = 50

EVENTS_NOTE = (
    "Sensor events are evidence, not proof of tampering. A door may be opened "
    "for an authorised inspection and a stop at a port or depot is normal. "
    "Route and geofence checks are not done (no planned route is stored)."
)


@dataclass
class SensorLimits:
    temp_min_c: float
    temp_max_c: float
    humidity_max_percent: float
    tilt_max: float
    vibration_max: float
    data_gap_minutes: float
    stop_minutes: float
    stop_radius_m: float
    # HIGH_VIBRATION / HIGH_TILT from backend-calculated MPU6050 values need
    # this many back-to-back readings over the limit (one bump is not an
    # event). Ready-made values from older devices still need only 1.
    imu_min_consecutive: int = 1

    @classmethod
    def from_settings(cls) -> "SensorLimits":
        return cls(
            temp_min_c=settings.sensor_temp_min_c,
            temp_max_c=settings.sensor_temp_max_c,
            humidity_max_percent=settings.sensor_humidity_max_percent,
            tilt_max=settings.sensor_tilt_max,
            vibration_max=settings.sensor_vibration_max,
            data_gap_minutes=settings.sensor_data_gap_minutes,
            stop_minutes=settings.sensor_stop_minutes,
            stop_radius_m=settings.sensor_stop_radius_m,
            imu_min_consecutive=max(1, int(settings.sensor_imu_min_consecutive)),
        )

    def as_dict(self) -> Dict[str, float]:
        return dict(self.__dict__)


def _num(value: Any) -> Optional[float]:
    return None if value is None else float(value)


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres (haversine)."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _position(reading: Any, last_known: Optional[tuple]) -> Optional[tuple]:
    lat, lon = _num(reading.latitude), _num(reading.longitude)
    if lat is not None and lon is not None:
        return (lat, lon)
    return last_known


def reading_snapshot(reading: Any) -> Dict[str, Any]:
    """A plain copy of one reading's values, kept with the event as evidence."""
    recorded = reading.recorded_at
    return {
        "reading_id": str(reading.id) if reading.id is not None else None,
        "recorded_at": recorded.isoformat() if isinstance(recorded, datetime) else recorded,
        "temperature_c": _num(reading.temperature_c),
        "humidity_percent": _num(reading.humidity_percent),
        "door_open": reading.door_open,
        "tilt": _num(reading.tilt),
        "vibration_level": _num(reading.vibration_level),
        "latitude": _num(reading.latitude),
        "longitude": _num(reading.longitude),
        # raw MPU6050 / GPS flag (empty for readings from older devices)
        "accel_x": _num(getattr(reading, "accel_x", None)),
        "accel_y": _num(getattr(reading, "accel_y", None)),
        "accel_z": _num(getattr(reading, "accel_z", None)),
        "gyro_x": _num(getattr(reading, "gyro_x", None)),
        "gyro_y": _num(getattr(reading, "gyro_y", None)),
        "gyro_z": _num(getattr(reading, "gyro_z", None)),
        "gps_valid": getattr(reading, "gps_valid", None),
    }


def _event(event_type, severity, readings, start, end, message, position, details=None, peak=None):
    anchor = readings[0]
    return {
        "event_type": event_type,
        "severity": severity,
        "started_at": start,
        "ended_at": end,
        "latitude": position[0] if position else None,
        "longitude": position[1] if position else None,
        "container_id": anchor.container_id,
        "anchor_reading_id": anchor.id,
        "reading_ids": [r.id for r in readings],
        "readings": [reading_snapshot(r) for r in readings[:MAX_SNAPSHOT_READINGS]],
        "peak_value": peak,
        "details": details or {},
        "message": message,
    }


def _threshold_events(
    readings: List[Any],
    attr: str,
    is_bad,
    event_type: str,
    label: str,
    unit: str,
    limit: float,
    direction: str,
    peak_fn,
    min_run_from_raw: int = 1,
) -> List[Dict[str, Any]]:
    """
    Merge back-to-back readings that break one limit into single events.
    min_run_from_raw: a run that contains readings whose value was
    calculated from raw MPU6050 samples (accel_x present) needs at least
    this many readings to become an event.
    """
    events: List[Dict[str, Any]] = []
    run: List[Any] = []
    last_pos = None
    run_pos = None

    def close_run():
        if not run:
            return
        from_raw = any(getattr(r, "accel_x", None) is not None for r in run)
        if from_raw and len(run) < min_run_from_raw:
            return  # too short: one bump / noise, not an event
        values = [_num(getattr(r, attr)) for r in run]
        peak = peak_fn(values)
        events.append(_event(
            event_type, REVIEW, list(run), run[0].recorded_at, run[-1].recorded_at,
            f"{label} {peak:g}{unit} (limit {limit:g}{unit}) in {len(run)} reading(s)",
            run_pos,
            details={"sensor": attr, "direction": direction, "limit": limit, "unit": unit.strip()},
            peak=peak,
        ))

    for reading in readings:
        last_pos = _position(reading, last_pos)
        value = _num(getattr(reading, attr))
        if value is None:
            continue  # missing value neither starts nor ends an event
        if is_bad(value):
            if not run:
                run_pos = last_pos
            run.append(reading)
        else:
            close_run()
            run = []
    close_run()
    return events


def _door_events(readings: List[Any]) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    previous: Optional[bool] = None
    current: Optional[Dict[str, Any]] = None
    current_readings: List[Any] = []
    last_pos = None

    def finish(closed_by=None):
        if current is None:
            return
        support = current_readings + ([closed_by] if closed_by is not None else [])
        current["reading_ids"] = [r.id for r in support]
        current["readings"] = [reading_snapshot(r) for r in support[:MAX_SNAPSHOT_READINGS]]
        if closed_by is not None:
            current["ended_at"] = closed_by.recorded_at
            minutes = (closed_by.recorded_at - current["started_at"]).total_seconds() / 60
            current["details"]["open_minutes"] = round(minutes, 1)
            current["message"] = (
                f"Container door opened during transit (closed again after {minutes:.0f} min)"
            )
        else:
            current["message"] = "Container door opened during transit (no CLOSED reading after it)"

    for reading in readings:
        last_pos = _position(reading, last_pos)
        state = reading.door_open
        if state is None:
            if current is not None:
                current_readings.append(reading)
            continue
        if state and previous is not True:
            current = _event(
                DOOR_OPEN, ALERT, [reading], reading.recorded_at, None,
                "Container door opened during transit", last_pos,
                details={
                    "temperature_c": _num(reading.temperature_c),
                    "humidity_percent": _num(reading.humidity_percent),
                    "tilt": _num(reading.tilt),
                    "vibration_level": _num(reading.vibration_level),
                },
            )
            current_readings = [reading]
            events.append(current)
        elif state and current is not None:
            current_readings.append(reading)
        elif not state and previous is True and current is not None:
            finish(closed_by=reading)
            current = None
            current_readings = []
        previous = state
    if current is not None:
        finish()
    return events


def _gap_events(readings: List[Any], limits: SensorLimits) -> List[Dict[str, Any]]:
    events = []
    last_pos = None
    for prev, cur in zip(readings, readings[1:]):
        last_pos = _position(prev, last_pos)
        minutes = (cur.recorded_at - prev.recorded_at).total_seconds() / 60
        if minutes > limits.data_gap_minutes:
            events.append(_event(
                DATA_GAP, REVIEW, [prev, cur], prev.recorded_at, cur.recorded_at,
                f"No sensor reading for {minutes:.0f} min (limit {limits.data_gap_minutes:g} min); "
                "the device may have been offline",
                last_pos,
                details={"gap_minutes": round(minutes, 1), "limit_minutes": limits.data_gap_minutes},
            ))
    return events


def _stop_events(readings: List[Any], limits: SensorLimits) -> List[Dict[str, Any]]:
    """A run of GPS readings all within stop_radius_m of its first point."""
    gps = [r for r in readings if r.latitude is not None and r.longitude is not None]
    events = []
    i = 0
    while i < len(gps):
        anchor = gps[i]
        a_lat, a_lon = float(anchor.latitude), float(anchor.longitude)
        j = i
        while j + 1 < len(gps) and _distance_m(
            a_lat, a_lon, float(gps[j + 1].latitude), float(gps[j + 1].longitude)
        ) <= limits.stop_radius_m:
            j += 1
        minutes = (gps[j].recorded_at - anchor.recorded_at).total_seconds() / 60
        if j > i and minutes > limits.stop_minutes:
            events.append(_event(
                LONG_STOP, REVIEW, gps[i:j + 1], anchor.recorded_at, gps[j].recorded_at,
                f"Container stayed within {limits.stop_radius_m:g} m for {minutes:.0f} min "
                f"(limit {limits.stop_minutes:g} min)",
                (a_lat, a_lon),
                details={
                    "stop_minutes": round(minutes, 1),
                    "radius_m": limits.stop_radius_m,
                    "limit_minutes": limits.stop_minutes,
                },
            ))
        i = j + 1
    return events


def detect_events(
    readings: Iterable[Any],
    limits: Optional[SensorLimits] = None,
) -> List[Dict[str, Any]]:
    """All events found in these readings (any order), sorted by start time."""
    limits = limits or SensorLimits.from_settings()
    ordered = sorted(readings, key=lambda r: r.recorded_at)
    events: List[Dict[str, Any]] = []
    events += _door_events(ordered)
    events += _threshold_events(
        ordered, "temperature_c", lambda v: v > limits.temp_max_c, TEMPERATURE_ALERT,
        "Temperature reached", " C", limits.temp_max_c, "high", max)
    events += _threshold_events(
        ordered, "temperature_c", lambda v: v < limits.temp_min_c, TEMPERATURE_ALERT,
        "Temperature fell to", " C", limits.temp_min_c, "low", min)
    events += _threshold_events(
        ordered, "humidity_percent", lambda v: v > limits.humidity_max_percent, HUMIDITY_ALERT,
        "Humidity reached", "%", limits.humidity_max_percent, "high", max)
    events += _threshold_events(
        ordered, "tilt", lambda v: v > limits.tilt_max, HIGH_TILT,
        "Tilt reached", "", limits.tilt_max, "high", max,
        min_run_from_raw=limits.imu_min_consecutive)
    events += _threshold_events(
        ordered, "vibration_level", lambda v: v > limits.vibration_max, HIGH_VIBRATION,
        "Vibration reached", "", limits.vibration_max, "high", max,
        min_run_from_raw=limits.imu_min_consecutive)
    events += _gap_events(ordered, limits)
    events += _stop_events(ordered, limits)
    events.sort(key=lambda e: (e["started_at"], e["event_type"]))
    return events


def analyse_sensor_events(
    readings: Iterable[Any],
    limits: Optional[SensorLimits] = None,
) -> Dict[str, Any]:
    """
    Pure analysis (no database). Returns
    {"status", "reading_count", "events", "counts", "limits", "note",
     "first_reading_at", "last_reading_at"}.
    status: ALERT (any door opening) > REVIEW (any other event) > OK
    (readings, no events) > NOT_AVAILABLE (no readings).
    """
    limits = limits or SensorLimits.from_settings()
    ordered = sorted(readings, key=lambda r: r.recorded_at)
    events = detect_events(ordered, limits)
    return {
        "status": summary_status(len(ordered), events),
        "reading_count": len(ordered),
        "first_reading_at": ordered[0].recorded_at if ordered else None,
        "last_reading_at": ordered[-1].recorded_at if ordered else None,
        "events": events,
        "counts": count_by_type(events),
        "limits": limits.as_dict(),
        "note": EVENTS_NOTE,
    }


def count_by_type(events: Iterable[Any]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for e in events:
        key = e["event_type"] if isinstance(e, dict) else e.event_type
        counts[key] = counts.get(key, 0) + 1
    return counts


def summary_status(reading_count: int, events: Iterable[Any]) -> str:
    events = list(events)
    if reading_count == 0 and not events:
        return NOT_AVAILABLE
    severities = [e["severity"] if isinstance(e, dict) else e.severity for e in events]
    if ALERT in severities:
        return ALERT
    if severities:
        return REVIEW
    return OK


def in_window(
    readings: Iterable[Any],
    start: Optional[datetime],
    end: Optional[datetime],
    attr: str = "recorded_at",
) -> List[Any]:
    """Items with start <= item.<attr> <= end (open ends allowed)."""
    out = []
    for r in readings:
        value = getattr(r, attr)
        if start is not None and value < start:
            continue
        if end is not None and value > end:
            continue
        out.append(r)
    return out
