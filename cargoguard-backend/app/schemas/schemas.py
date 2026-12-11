
import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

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
    pending_review_count: int
    risk_breakdown: dict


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
    """
    container_id: str = Field(..., min_length=1, description='Container number, e.g. "CONT-001" (or the container UUID)')
    device_id: Optional[str] = Field(None, description="Registered IoT device id, e.g. ESP32-01")

    temperature: Optional[float] = Field(None, ge=-60, le=100)
    humidity: Optional[float] = Field(None, ge=0, le=100)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    door_status: Optional[str] = Field(None, description='"OPEN" or "CLOSED"')
    vibration: Optional[float] = Field(None, ge=0)
    tilt: Optional[float] = Field(None, description="Degrees, or true/false from a tilt switch")

    recorded_at: Optional[datetime] = None

    @field_validator("door_status")
    @classmethod
    def _check_door(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if v not in ("OPEN", "CLOSED"):
            raise ValueError('door_status must be "OPEN" or "CLOSED"')
        return v

    @field_validator("tilt", mode="before")
    @classmethod
    def _tilt_bool(cls, v):
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        return v

    def sensor_values(self) -> dict:
        """Sensor values mapped to the sensor_readings column names."""
        door_open = None if self.door_status is None else self.door_status == "OPEN"
        return {
            "temperature_c": self.temperature,
            "humidity_percent": self.humidity,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "door_open": door_open,
            "vibration_level": self.vibration,
            "tilt": self.tilt,
        }


class DeviceReadingOut(BaseModel):
    reading: SensorReadingOut
    container_number: str
    missing_fields: List[str] = []
