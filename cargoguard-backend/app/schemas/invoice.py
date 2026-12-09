"""
Schemas for invoices, combined detections and invoice-vs-X-ray comparison.

The invoice shape is the one Gayatri's OCR + Mistral step will produce.
Each item may use "name" or "description"; quantity, weight and unit are
optional. Extra fields are kept and ignored.
"""
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


# =====================================================
# INVOICE
# =====================================================

WEIGHT_UNITS_TO_KG = {"kg": 1.0, "kgs": 1.0, "g": 0.001, "t": 1000.0, "tonne": 1000.0, "lb": 0.453592, "lbs": 0.453592}


class InvoiceItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    quantity: Optional[float] = Field(None, ge=0)
    weight: Optional[float] = Field(None, ge=0, description="Total weight of this line")
    unit: Optional[str] = Field(None, description="Weight unit: kg (default), g, t, lb")

    @model_validator(mode="after")
    def _needs_a_name(self):
        if not (self.name and self.name.strip()) and not (self.description and self.description.strip()):
            raise ValueError("each invoice item needs a 'name' or a 'description'")
        return self

    @property
    def label(self) -> str:
        """The text used for matching: name first, then description."""
        return (self.name or self.description or "").strip()


class InvoiceIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    items: List[InvoiceItem] = Field(default_factory=list)
    source: str = Field("manual", pattern="^(manual|ocr)$")


class InvoiceOut(BaseModel):
    id: uuid.UUID
    shipment_id: uuid.UUID
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    items: List[Dict[str, Any]] = []
    source: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# =====================================================
# COMBINED DETECTIONS (YOLO now; OWLv2 / CLIP later)
# =====================================================

class BBox(BaseModel):
    x: float
    y: float
    width: float
    height: float


class DetectedItem(BaseModel):
    """
    One item seen in the scan, from one model. Scores from different models
    are kept in different fields and are never compared with each other:
    YOLO fills `confidence`, zero-shot models will fill `similarity`.
    """
    name: str                      # the model's own label, e.g. "Folding_Knife"
    canonical_name: Optional[str]  # shared name used for matching, e.g. "knife"
    source: str                    # "YOLO" (Phase 1); later "OPEN_VOCAB", "CLIP_SCENE"
    model: str
    score_type: str                # "detector_confidence" | "open_vocab_score" | "scene_similarity"
    confidence: Optional[float] = None
    similarity: Optional[float] = None
    bbox: Optional[BBox] = None
    is_prohibited: bool = False
    validation_status: str         # "validated_on_baggage" | "experimental" | "scene_hint"
    above_threshold: bool = True   # False = shown for review only, not used for matching
    notes: Optional[str] = None
    corroborated_by: List[Dict[str, Any]] = []


# =====================================================
# INVOICE vs X-RAY COMPARISON
# =====================================================

class LineResult(BaseModel):
    """Result for one invoice line."""
    item: str
    canonical_name: Optional[str] = None
    quantity: Optional[float] = None
    status: str          # MATCHED | POSSIBLE_MATCH | NEEDS_VERIFICATION
    reason_code: str     # e.g. DETECTED_BY_YOLO, NOT_DETECTED, NO_MODEL_FOR_CATEGORY
    reason: str
    evidence: List[DetectedItem] = []
    seen_count: Optional[int] = None


class UndeclaredResult(BaseModel):
    """Something seen in the scan that is not on the invoice."""
    detected: DetectedItem
    status: str          # UNDECLARED | POSSIBLE_UNDECLARED
    reason: str


class Discrepancy(BaseModel):
    kind: str            # "quantity" | "weight"
    item: Optional[str] = None
    declared: Optional[float] = None
    observed: Optional[float] = None
    message: str


class ComparisonSummary(BaseModel):
    matched: int = 0
    possible_match: int = 0
    needs_verification: int = 0
    undeclared: int = 0
    possible_undeclared: int = 0
    discrepancies: int = 0
    text: str = ""


class InvoiceComparisonOut(BaseModel):
    status: str          # "success" | "no_invoice" | "failed"
    invoice_number: Optional[str] = None
    detection_sources: List[str] = []
    lines: List[LineResult] = []
    undeclared: List[UndeclaredResult] = []
    low_confidence: List[DetectedItem] = []
    discrepancies: List[Discrepancy] = []
    summary: ComparisonSummary = ComparisonSummary()
    notes: List[str] = []
