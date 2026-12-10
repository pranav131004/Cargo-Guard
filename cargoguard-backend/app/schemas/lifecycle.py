"""Response models for the shipment lifecycle endpoints (read-only)."""
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from app.schemas.invoice import InvoiceComparisonOut, InvoiceOut
from app.schemas.schemas import InspectionDecisionOut, ScanComparisonOut, ShipmentOut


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


class SensorEventAckIn(BaseModel):
    action: str  # ACKNOWLEDGED | AUTHORISED (DOOR_OPEN only, remarks required)
    remarks: Optional[str] = None


class SensorEventAckOut(BaseModel):
    id: uuid.UUID
    event_id: uuid.UUID
    officer_id: uuid.UUID
    action: str
    remarks: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SensorEventOut(BaseModel):
    id: uuid.UUID
    event_key: str
    shipment_id: uuid.UUID
    container_id: Optional[uuid.UUID] = None
    anchor_reading_id: uuid.UUID
    event_type: str
    severity: str  # ALERT | REVIEW
    started_at: datetime
    ended_at: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    peak_value: Optional[float] = None
    message: str
    details: Dict[str, Any] = {}
    reading_ids: List[str] = []
    readings: List[Dict[str, Any]] = []
    detected_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    # Between the first baseline scan and the latest destination scan
    in_transit_window: bool = True
    # UNREVIEWED | ACKNOWLEDGED | AUTHORISED (from the acknowledgements)
    review_status: str = "UNREVIEWED"
    acknowledgements: List[SensorEventAckOut] = []

    class Config:
        from_attributes = True


class TransitWindowOut(BaseModel):
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    start_source: str  # baseline_scan | none
    end_source: str    # destination_scan | now


class SensorEventsOut(BaseModel):
    # Over events in the transit window: ALERT = a door opening not marked
    # AUTHORISED; REVIEW = any other event; OK = readings, no events;
    # NOT_AVAILABLE = no readings and no events.
    status: str
    window: TransitWindowOut
    reading_count: int
    events: List[SensorEventOut] = []
    counts: Dict[str, int] = {}
    unreviewed_count: int = 0
    limits: Dict[str, float] = {}
    note: str


class ProcessEventsOut(BaseModel):
    created: int
    extended: int
    unchanged: int
    total_events: int


# =====================================================
# COMBINED INSPECTION REPORT (Step 3)
# =====================================================

class RiskFactorOut(BaseModel):
    factor_id: str
    kind: str
    level: str  # HIGH | MEDIUM | LOW | INFO | INCOMPLETE
    title: str
    facts: List[str] = []
    modules: List[str] = []
    item_label: Optional[str] = None
    confidence: Optional[float] = None
    event_ids: List[str] = []


class CheckOut(BaseModel):
    check: str
    status: str  # OK | INFO | REVIEW | ALERT | NOT_AVAILABLE
    result: str
    data_sources: Optional[str] = None
    scan: Optional[str] = None


class LifecycleAssessmentOut(BaseModel):
    verdict: str  # SAFE | SUSPICIOUS | MANUAL_INSPECTION
    suggested_action: str
    decision_rule: str
    assessment_stage: str  # NO_SCANS | BASELINE_ONLY | DESTINATION_ONLY | COMPLETE
    reasons: List[str] = []
    factors: List[RiskFactorOut] = []
    checks: List[CheckOut] = []
    limitations: List[str] = []


class ReportScanOut(BaseModel):
    scan: StageScanOut
    detections: List[Dict[str, Any]] = []
    scan_verdict: Optional[str] = None
    scan_verdict_reason: Optional[str] = None
    risk_level: Optional[str] = None
    risk_score: Optional[float] = None
    ssim_comparison: Optional[ScanComparisonOut] = None
    invoice_comparison: Optional[InvoiceComparisonOut] = None


class TimelineStepOut(BaseModel):
    stage: str
    status: str
    at: Optional[datetime] = None
    detail: Optional[str] = None


class ReportContainerOut(BaseModel):
    id: uuid.UUID
    container_number: str
    status: Optional[str] = None
    monitoring_mode: Optional[str] = None


class ReportSensorsOut(BaseModel):
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
    reading_count: int = 0
    data_sources: Dict[str, int] = {}
    events: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    note: str


class ReportDiffOut(BaseModel):
    rows: List[DetectionDiffRow] = []
    note: str


class InspectionReportOut(BaseModel):
    generated_at: datetime
    shipment: ShipmentOut
    container: Optional[ReportContainerOut] = None
    # REGISTERED | BASELINE_INSPECTED | IN_TRANSIT | ARRIVED_INSPECTED | DECIDED
    lifecycle_status: str
    timeline: List[TimelineStepOut] = []
    invoice: Optional[InvoiceOut] = None
    baseline: Optional[ReportScanOut] = None
    destination: Optional[ReportScanOut] = None
    detection_diff: ReportDiffOut
    sensors: ReportSensorsOut
    assessment: LifecycleAssessmentOut
    decisions: List[InspectionDecisionOut] = []
