
import math
import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.explanation import RiskExplanation
from app.schemas.invoice import InvoiceComparisonOut


# =====================================================
# AUTHENTICATION
# =====================================================

class OfficerCreate(BaseModel):
    full_name: str
    email: EmailStr
    password: str


class OfficerLogin(BaseModel):
    email: EmailStr
    password: str


class OfficerOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: EmailStr
    role: str

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    officer: OfficerOut


# =====================================================
# SHIPMENTS
# =====================================================

class ShipmentCreate(BaseModel):
    shipment_ref: str
    importer_name: Optional[str] = None
    exporter_name: Optional[str] = None
    origin_country: Optional[str] = None
    destination_country: Optional[str] = None
    declared_contents: Optional[str] = None
    declared_category: Optional[str] = None
    declared_weight_kg: Optional[float] = None
    declared_value: Optional[float] = None


class ShipmentOut(ShipmentCreate):
    id: uuid.UUID
    document_path: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# =====================================================
# DETECTIONS
# =====================================================

class DetectionOut(BaseModel):
    id: uuid.UUID
    item_label: str
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    is_prohibited: bool

    class Config:
        from_attributes = True


# =====================================================
# SCANS
# =====================================================

class ScanOut(BaseModel):
    id: uuid.UUID
    shipment_id: uuid.UUID
    image_path: str
    status: str
    uploaded_at: datetime
    # BASELINE_INSPECTION | DESTINATION_INSPECTION | null (no stage given)
    inspection_stage: Optional[str] = None
    container_id: Optional[uuid.UUID] = None

    class Config:
        from_attributes = True


# =====================================================
# RISK ASSESSMENT
# =====================================================

class RiskAssessmentOut(BaseModel):
    id: uuid.UUID
    shipment_id: uuid.UUID
    scan_id: Optional[uuid.UUID]
    risk_level: str
    risk_score: float
    reasons: List[str]
    inconsistencies: List[str]
    created_at: datetime

    class Config:
        from_attributes = True


# =====================================================
# SSIM COMPARISON
# =====================================================

class DifferenceRegionOut(BaseModel):
    x: int
    y: int
    width: int
    height: int
    area: float
    mean_diff: float
    max_diff: int


class ScanComparisonOut(BaseModel):
    """SSIM comparison with a reference image. Pixel boxes are on the current scan."""
    status: str  # "success" | "failed" | "skipped"
    reference_source: Optional[str] = None  # "uploaded" | "previous_scan" | "baseline_scan"
    reference_scan_id: Optional[uuid.UUID] = None
    ssim_score: Optional[float] = None
    similarity_percentage: Optional[float] = None
    changed_region_count: Optional[int] = None
    difference_regions: List[DifferenceRegionOut] = []
    was_resized: Optional[bool] = None
    highlighted_image_path: Optional[str] = None
    difference_map_path: Optional[str] = None
    message: Optional[str] = None

    class Config:
        from_attributes = True


# =====================================================
# COMBINED ANALYSIS RESPONSE
# =====================================================

class CargoDetectionOut(BaseModel):
    """One Model 2 box. Same box format as DetectionOut."""
    item_label: str
    canonical_name: Optional[str] = None
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float


class CargoModelRunOut(BaseModel):
    """
    Model 2 (general cargo items) result for a scan. Used only for invoice
    matching; it never changes the risk score or the verdict.
    """
    status: str                      # "completed" | "failed"
    model_name: str
    categories: List[str] = []       # invoice categories this model can see
    class_names: List[str] = []
    detections: List[CargoDetectionOut] = []
    error: Optional[str] = None


class AnalysisResult(BaseModel):
    scan: ScanOut
    # Why the risk score is what it is (Shapley values over the rules)
    explanation: Optional[RiskExplanation] = None
    detections: List[DetectionOut]
    risk_assessment: RiskAssessmentOut
    shipment: ShipmentOut
    # Final screening verdict: SAFE, SUSPICIOUS or MANUAL_INSPECTION.
    # Added on top of risk_level/risk_score, which are unchanged.
    verdict: Optional[str] = None
    verdict_reason: Optional[str] = None
    # SSIM comparison with a reference scan (null if not run)
    ssim_comparison: Optional[ScanComparisonOut] = None
    # Invoice vs X-ray comparison (null if the shipment has no invoice).
    # Extra information only: it never changes risk_score or verdict.
    invoice_comparison: Optional[InvoiceComparisonOut] = None
    # Model 2 output (null when Model 2 is off or did not run on this scan)
    cargo_detections: Optional[CargoModelRunOut] = None


# =====================================================
# INSPECTION DECISION
# =====================================================

class InspectionDecisionCreate(BaseModel):
    shipment_id: uuid.UUID
    decision: str
    notes: Optional[str] = None


class InspectionDecisionOut(InspectionDecisionCreate):
    id: uuid.UUID
    officer_id: Optional[uuid.UUID]
    decided_at: datetime

    class Config:
        from_attributes = True


# =====================================================
# DASHBOARD
# =====================================================

class DashboardSummary(BaseModel):
    total_shipments: int
    total_scans_today: int
    high_risk_count: int
    # Scans still being processed (kept for compatibility; same as processing_scans)
    pending_review_count: int
    # Per-scan risk assessments by level (not per shipment)
    risk_breakdown: dict

    # Added for the container / inspection dashboard (all from the database)
    processing_scans: int = 0
    containers_total: int = 0
    devices: dict = {}              # {"total", "ONLINE", "STALE", "OFFLINE"}
    inspection_stages: dict = {}    # {stage: number of inspection cases}
    verdicts: dict = {}             # combined verdicts of cases with a destination scan
    unreviewed_alerts: int = 0      # ALERT sensor events with no officer review
    recent_events: list = []        # newest sensor events, all containers


# =====================================================
# CONTAINER MANAGEMENT
# =====================================================

class ContainerCreate(BaseModel):
    container_number: str
    container_type: Optional[str] = "standard"
    seal_number: Optional[str] = None
    status: Optional[str] = "registered"
    monitoring_mode: str = "simulated"
    current_latitude: Optional[float] = None
    current_longitude: Optional[float] = None


class ContainerOut(ContainerCreate):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ContainerListOut(ContainerOut):
    # Live status, only with GET /containers?include_status=true (else null)
    live: Optional[dict] = None


class InspectionCaseOut(BaseModel):
    """One inspection case = one shipment (see services/inspection_cases.py)."""
    shipment_id: uuid.UUID
    shipment_ref: str
    declared_contents: Optional[str] = None
    created_at: datetime
    container: Optional[dict] = None
    assignment_active: bool
    has_invoice: bool
    lifecycle_status: str
    stage: str
    baseline_scan: Optional[dict] = None
    destination_scan: Optional[dict] = None
    verdict: Optional[str] = None
    assessment_stage: Optional[str] = None
    transit_event_count: int = 0
    transit_reading_count: int = 0
    latest_decision: Optional[dict] = None


class ContainerAssignmentCreate(BaseModel):
    shipment_id: uuid.UUID


class ContainerAssignmentOut(BaseModel):
    id: uuid.UUID
    container_id: uuid.UUID
    shipment_id: uuid.UUID
    assigned_at: datetime
    released_at: Optional[datetime] = None
    assignment_status: str

    class Config:
        from_attributes = True


class ContainerDetailOut(ContainerOut):
    assignments: List[ContainerAssignmentOut] = Field(
        default_factory=list
    )
    devices: List["IoTDeviceOut"] = Field(
        default_factory=list
    )


# =====================================================
# IOT DEVICE MANAGEMENT
# =====================================================

class IoTDeviceCreate(BaseModel):
    device_id: str
    container_id: Optional[uuid.UUID] = None
    device_type: str = "ESP32"


class IoTDeviceMove(BaseModel):
    # Container the device reports for from now on
    container_id: uuid.UUID


class IoTDeviceOut(BaseModel):
    id: uuid.UUID
    device_id: str
    container_id: Optional[uuid.UUID] = None
    device_type: str
    connection_status: str
    last_seen_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


# Resolve forward reference used by ContainerDetailOut
ContainerDetailOut.model_rebuild()


# =====================================================
# SENSOR MONITORING
# =====================================================

class SensorReadingCreate(BaseModel):
    # Existing shipment association retained
    shipment_id: uuid.UUID

    # Existing device identifier retained
    device_id: Optional[str] = None

    # New container/device associations
    container_id: Optional[uuid.UUID] = None
    iot_device_id: Optional[uuid.UUID] = None

    # Sensor values
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = None
    door_open: Optional[bool] = None

    latitude: Optional[float] = None
    longitude: Optional[float] = None

    vibration_level: Optional[float] = None
    tilt: Optional[float] = None

    # Real, simulated or legacy data
    data_source: str = "legacy"
    data_quality: str = "unverified"

    recorded_at: Optional[datetime] = None


class SensorReadingOut(BaseModel):
    id: uuid.UUID
    shipment_id: uuid.UUID

    device_id: Optional[str] = None
    container_id: Optional[uuid.UUID] = None
    iot_device_id: Optional[uuid.UUID] = None

    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = None
    door_open: Optional[bool] = None

    latitude: Optional[float] = None
    longitude: Optional[float] = None

    vibration_level: Optional[float] = None
    tilt: Optional[float] = None

    # Raw MPU6050 values (m/s^2, deg/s) and GPS fix flag; empty for older readings
    accel_x: Optional[float] = None
    accel_y: Optional[float] = None
    accel_z: Optional[float] = None
    gyro_x: Optional[float] = None
    gyro_y: Optional[float] = None
    gyro_z: Optional[float] = None
    gps_valid: Optional[bool] = None

    data_source: str = "legacy"
    data_quality: str = "unverified"

    recorded_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True


# =====================================================
# ESP32 DEVICE READINGS
# =====================================================

class DeviceReadingCreate(BaseModel):
    """
    JSON sent by the ESP32, using its own field names. Every sensor value
    is optional, so a reading with a broken sensor is still accepted.

    Accepts the Arduino payload as it is:
      {"temperature": 28.3, "humidity": 63.2,
       "ax": 0.12, "ay": -0.05, "az": 9.79,      (m/s^2)
       "gx": -1.96, "gy": 0.4, "gz": 0.1,        (deg/s)
       "door_status": "CLOSED", "gps_valid": false,
       "latitude": null, "longitude": null}
    plus device_id (and/or container_id). Older payloads with ready-made
    "vibration" and "tilt" still work.
    """
    # Container number or UUID. Optional when device_id is a registered device
    # that is linked to a container: the container is then taken from the device.
    container_id: Optional[str] = Field(None, description='Container number, e.g. "CONT-001" (or the container UUID)')
    device_id: Optional[str] = Field(None, description="Registered IoT device id, e.g. ESP32-01")

    temperature: Optional[float] = Field(None, ge=-60, le=100, allow_inf_nan=False)
    humidity: Optional[float] = Field(None, ge=0, le=100, allow_inf_nan=False)
    latitude: Optional[float] = Field(None, ge=-90, le=90, allow_inf_nan=False)
    longitude: Optional[float] = Field(None, ge=-180, le=180, allow_inf_nan=False)
    gps_valid: Optional[bool] = Field(None, description="false = no GPS fix (position ignored)")
    door_status: Optional[str] = Field(None, description='"OPEN", "CLOSED" or "UNKNOWN"')

    # Raw MPU6050 (Arduino field names). Limits are the sensor's widest ranges
    # (+-16 g, +-2000 deg/s); anything outside is a corrupted value.
    ax: Optional[float] = Field(None, ge=-160, le=160, allow_inf_nan=False, description="m/s^2")
    ay: Optional[float] = Field(None, ge=-160, le=160, allow_inf_nan=False, description="m/s^2")
    az: Optional[float] = Field(None, ge=-160, le=160, allow_inf_nan=False, description="m/s^2")
    gx: Optional[float] = Field(None, ge=-2000, le=2000, allow_inf_nan=False, description="deg/s")
    gy: Optional[float] = Field(None, ge=-2000, le=2000, allow_inf_nan=False, description="deg/s")
    gz: Optional[float] = Field(None, ge=-2000, le=2000, allow_inf_nan=False, description="deg/s")

    # Ready-made values from older devices (used as sent if present)
    vibration: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    tilt: Optional[float] = Field(None, allow_inf_nan=False, description="Degrees, or true/false from a tilt switch")

    recorded_at: Optional[datetime] = None

    @field_validator("*", mode="before")
    @classmethod
    def _non_finite_as_text(cls, v):
        # NaN / Infinity (accepted by the JSON parser) are rejected by
        # allow_inf_nan=False. Passing them on as text keeps the 422 error
        # body valid JSON (a raw NaN in it would turn the 422 into a 500).
        if isinstance(v, float) and not math.isfinite(v):
            return str(v)
        return v

    @field_validator("container_id", "device_id")
    @classmethod
    def _blank_to_none(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return v.strip()

    @field_validator("door_status")
    @classmethod
    def _check_door(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if v not in ("OPEN", "CLOSED", "UNKNOWN"):
            raise ValueError('door_status must be "OPEN", "CLOSED" or "UNKNOWN"')
        return v

    @field_validator("tilt", mode="before")
    @classmethod
    def _tilt_bool(cls, v):
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        return v

    @model_validator(mode="after")
    def _container_or_device(self):
        if not self.container_id and not self.device_id:
            raise ValueError("Send container_id, or the device_id of a registered device linked to a container")
        return self

    def sensor_values(self) -> dict:
        """Sensor values mapped to the sensor_readings column names."""
        door_open = None
        if self.door_status in ("OPEN", "CLOSED"):
            door_open = self.door_status == "OPEN"  # UNKNOWN -> not known
        return {
            "temperature_c": self.temperature,
            "humidity_percent": self.humidity,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "gps_valid": self.gps_valid,
            "door_open": door_open,
            "vibration_level": self.vibration,
            "tilt": self.tilt,
            "accel_x": self.ax,
            "accel_y": self.ay,
            "accel_z": self.az,
            "gyro_x": self.gx,
            "gyro_y": self.gy,
            "gyro_z": self.gz,
        }


class DeviceReadingOut(BaseModel):
    reading: SensorReadingOut
    container_number: str
    missing_fields: List[str] = []
    # Why a value was ignored or not calculated (GPS without fix, sensor
    # accelerating so no tilt, ...). Empty when everything was used.
    notes: List[str] = []
