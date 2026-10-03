import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr


# ---------- Auth ----------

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


# ---------- Shipments ----------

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


# ---------- Detections ----------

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


# ---------- Scans ----------

class ScanOut(BaseModel):
    id: uuid.UUID
    shipment_id: uuid.UUID
    image_path: str
    status: str
    uploaded_at: datetime

    class Config:
        from_attributes = True


# ---------- Risk ----------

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


# ---------- Combined analyze response (drives Analyze.jsx) ----------

class AnalysisResult(BaseModel):
    scan: ScanOut
    detections: List[DetectionOut]
    risk_assessment: RiskAssessmentOut
    shipment: ShipmentOut


# ---------- Inspection decision ----------

class InspectionDecisionCreate(BaseModel):
    shipment_id: uuid.UUID
    decision: str  # cleared | flagged | seized | rejected
    notes: Optional[str] = None


class InspectionDecisionOut(InspectionDecisionCreate):
    id: uuid.UUID
    officer_id: Optional[uuid.UUID]
    decided_at: datetime

    class Config:
        from_attributes = True


# ---------- Dashboard ----------

class DashboardSummary(BaseModel):
    total_shipments: int
    total_scans_today: int
    high_risk_count: int
    pending_review_count: int
    risk_breakdown: dict  # {"low": 10, "medium": 4, "high": 2, "critical": 1}
