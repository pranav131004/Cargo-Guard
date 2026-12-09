"""
In-transit sensor event analysis (IN_TRANSIT_MONITORING).

Turns a shipment's stored sensor readings into events an officer can read:

  DOOR_OPENED          door went from closed/unknown to OPEN        -> ALERT
  TEMPERATURE_HIGH/LOW temperature outside the configured limits    -> REVIEW
  HUMIDITY_HIGH        humidity above the configured limit          -> REVIEW
  TILT_HIGH            tilt above the configured limit              -> REVIEW
  VIBRATION_HIGH       vibration above the configured limit         -> REVIEW
  DATA_GAP             no reading for longer than the configured gap -> REVIEW
  LONG_STOP            container stayed in one place too long       -> REVIEW

Back-to-back readings outside a limit are merged into one event (with
start, end, peak value and reading count), so one long problem is one event.

Events are computed from the readings every time (nothing is stored), so
changing a limit in .env changes the result without a migration.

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

DOOR_OPENED = "DOOR_OPENED"
TEMPERATURE_HIGH = "TEMPERATURE_HIGH"
TEMPERATURE_LOW = "TEMPERATURE_LOW"
HUMIDITY_HIGH = "HUMIDITY_HIGH"
TILT_HIGH = "TILT_HIGH"
VIBRATION_HIGH = "VIBRATION_HIGH"
DATA_GAP = "DATA_GAP"
LONG_STOP = "LONG_STOP"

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


def _event(event_type, severity, start, end, message, position, container_id, **extra):
    return {
        "event_type": event_type,
        "severity": severity,
        "started_at": start,
        "ended_at": end,
        "latitude": position[0] if position else None,
        "longitude": position[1] if position else None,
        "container_id": container_id,
        "message": message,
        **extra,
    }


def _threshold_events(
    readings: List[Any],
    attr: str,
    is_bad,
    event_type: str,
    label: str,
    unit: str,
    limit_text: str,
    peak_fn,
) -> List[Dict[str, Any]]:
    """Merge back-to-back readings that break one limit into single events."""
    events: List[Dict[str, Any]] = []
    run: List[Any] = []
    last_pos = None
    run_pos = None

    def close_run():
        if not run:
            return
        values = [_num(getattr(r, attr)) for r in run]
        peak = peak_fn(values)
        events.append(_event(
            event_type, REVIEW, run[0].recorded_at, run[-1].recorded_at,
            f"{label} {peak:g}{unit} ({limit_text}) in {len(run)} reading(s)",
            run_pos, run[0].container_id,
            peak_value=peak, reading_count=len(run),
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
    open_event: Optional[Dict[str, Any]] = None
    last_pos = None
    for reading in readings:
        last_pos = _position(reading, last_pos)
        state = reading.door_open
        if state is None:
            continue
        if state and previous is not True:
            open_event = _event(
                DOOR_OPENED, ALERT, reading.recorded_at, None,
                "Container door opened during transit",
                last_pos, reading.container_id,
                temperature_c=_num(reading.temperature_c),
                humidity_percent=_num(reading.humidity_percent),
                tilt=_num(reading.tilt),
                vibration_level=_num(reading.vibration_level),
            )
            events.append(open_event)
        elif not state and previous is True and open_event is not None:
            open_event["ended_at"] = reading.recorded_at
            minutes = (reading.recorded_at - open_event["started_at"]).total_seconds() / 60
            open_event["message"] = (
                f"Container door opened during transit (closed again after {minutes:.0f} min)"
            )
            open_event = None
        previous = state
    if open_event is not None:
        open_event["message"] = "Container door opened during transit (no CLOSED reading after it)"
    return events


def _gap_events(readings: List[Any], limits: SensorLimits) -> List[Dict[str, Any]]:
    events = []
    last_pos = None
    for prev, cur in zip(readings, readings[1:]):
        last_pos = _position(prev, last_pos)
        minutes = (cur.recorded_at - prev.recorded_at).total_seconds() / 60
        if minutes > limits.data_gap_minutes:
            events.append(_event(
                DATA_GAP, REVIEW, prev.recorded_at, cur.recorded_at,
                f"No sensor reading for {minutes:.0f} min (limit {limits.data_gap_minutes:g} min); "
                "the device may have been offline",
                last_pos, cur.container_id, gap_minutes=round(minutes, 1),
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
                LONG_STOP, REVIEW, anchor.recorded_at, gps[j].recorded_at,
                f"Container stayed within {limits.stop_radius_m:g} m for {minutes:.0f} min "
                f"(limit {limits.stop_minutes:g} min)",
                (a_lat, a_lon), anchor.container_id, stop_minutes=round(minutes, 1),
            ))
        i = j + 1
    return events


def analyse_sensor_events(
    readings: Iterable[Any],
    limits: Optional[SensorLimits] = None,
) -> Dict[str, Any]:
    """
    readings: SensorReading rows (any order). Returns
    {"status", "reading_count", "events", "counts", "limits", "note",
     "first_reading_at", "last_reading_at"}.
    status: ALERT (any door opening) > REVIEW (any other event) > OK
    (readings, no events) > NOT_AVAILABLE (no readings).
    """
    limits = limits or SensorLimits.from_settings()
    ordered = sorted(readings, key=lambda r: r.recorded_at)

    events: List[Dict[str, Any]] = []
    events += _door_events(ordered)
    events += _threshold_events(
        ordered, "temperature_c", lambda v: v > limits.temp_max_c, TEMPERATURE_HIGH,
        "Temperature reached", " C", f"limit {limits.temp_max_c:g} C", max)
    events += _threshold_events(
        ordered, "temperature_c", lambda v: v < limits.temp_min_c, TEMPERATURE_LOW,
        "Temperature fell to", " C", f"limit {limits.temp_min_c:g} C", min)
    events += _threshold_events(
        ordered, "humidity_percent", lambda v: v > limits.humidity_max_percent, HUMIDITY_HIGH,
        "Humidity reached", "%", f"limit {limits.humidity_max_percent:g}%", max)
    events += _threshold_events(
        ordered, "tilt", lambda v: v > limits.tilt_max, TILT_HIGH,
        "Tilt reached", "", f"limit {limits.tilt_max:g}", max)
    events += _threshold_events(
        ordered, "vibration_level", lambda v: v > limits.vibration_max, VIBRATION_HIGH,
        "Vibration reached", "", f"limit {limits.vibration_max:g}", max)
    events += _gap_events(ordered, limits)
    events += _stop_events(ordered, limits)
    events.sort(key=lambda e: e["started_at"])

    counts: Dict[str, int] = {}
    for e in events:
        counts[e["event_type"]] = counts.get(e["event_type"], 0) + 1

    if not ordered:
        status = NOT_AVAILABLE
    elif any(e["severity"] == ALERT for e in events):
        status = ALERT
    elif events:
        status = REVIEW
    else:
        status = OK

    return {
        "status": status,
        "reading_count": len(ordered),
        "first_reading_at": ordered[0].recorded_at if ordered else None,
        "last_reading_at": ordered[-1].recorded_at if ordered else None,
        "events": events,
        "counts": counts,
        "limits": limits.as_dict(),
        "note": EVENTS_NOTE,
    }


def in_window(
    readings: Iterable[Any],
    start: Optional[datetime],
    end: Optional[datetime],
) -> List[Any]:
    """Readings with start <= recorded_at <= end (open ends allowed)."""
    out = []
    for r in readings:
        if start is not None and r.recorded_at < start:
            continue
        if end is not None and r.recorded_at > end:
            continue
        out.append(r)
    return out
