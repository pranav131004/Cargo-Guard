"""Response models for the shipment lifecycle endpoints (read-only)."""
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel


class StageScanOut(BaseModel):
    id: uuid.UUID
    inspection_stage: Optional[str] = None
    container_id: Optional[uuid.UUID] = None
    image_path: str
    uploaded_at: datetime

    class Config:
        from_attributes = True


class DetectionDiffRow(BaseModel):
    item_label: str
    baseline_count: int
    destination_count: int
    count_change: int
    status: str  # NEWLY_DETECTED | PERSISTENT | NO_LONGER_DETECTED
    baseline_max_confidence: Optional[float] = None
    destination_max_confidence: Optional[float] = None
    is_prohibited: bool


class DetectionDiffOut(BaseModel):
    status: str  # success | not_available
    message: Optional[str] = None
    baseline_scan: Optional[StageScanOut] = None
    destination_scan: Optional[StageScanOut] = None
    rows: List[DetectionDiffRow] = []
    newly_detected: int = 0
    persistent: int = 0
    no_longer_detected: int = 0
    note: str


class SensorEventOut(BaseModel):
    event_type: str
    severity: str  # ALERT | REVIEW
    started_at: datetime
    ended_at: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    container_id: Optional[uuid.UUID] = None
    message: str
    peak_value: Optional[float] = None
    reading_count: Optional[int] = None
    gap_minutes: Optional[float] = None
    stop_minutes: Optional[float] = None
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = None
    tilt: Optional[float] = None
    vibration_level: Optional[float] = None


class TransitWindowOut(BaseModel):
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    start_source: str  # baseline_scan | none
    end_source: str    # destination_scan | now


class SensorEventsOut(BaseModel):
    status: str  # ALERT | REVIEW | OK | NOT_AVAILABLE
    window: TransitWindowOut
    reading_count: int
    first_reading_at: Optional[datetime] = None
    last_reading_at: Optional[datetime] = None
    events: List[SensorEventOut] = []
    counts: Dict[str, int] = {}
    limits: Dict[str, float] = {}
    note: str
