import uuid
from datetime import datetime

from sqlalchemy import (
    Column, String, Text, Numeric, Boolean, ForeignKey, TIMESTAMP, func
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.database import Base


class Officer(Base):
    __tablename__ = "officers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name = Column(Text, nullable=False)
    email = Column(Text, unique=True, nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(Text, nullable=False, default="officer")
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_ref = Column(Text, unique=True, nullable=False)
    importer_name = Column(Text)
    exporter_name = Column(Text)
    origin_country = Column(Text)
    destination_country = Column(Text)
    declared_contents = Column(Text)
    declared_category = Column(Text)
    declared_weight_kg = Column(Numeric)
    declared_value = Column(Numeric)
    document_path = Column(Text)
    created_by = Column(UUID(as_uuid=True), ForeignKey("officers.id"))
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    scans = relationship("Scan", back_populates="shipment", cascade="all, delete-orphan")
    risk_assessments = relationship("RiskAssessment", back_populates="shipment", cascade="all, delete-orphan")


class Scan(Base):
    __tablename__ = "scans"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id = Column(UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False)
    image_path = Column(Text, nullable=False)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("officers.id"))
    status = Column(Text, nullable=False, default="processing")
    uploaded_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    processed_at = Column(TIMESTAMP(timezone=True))

    shipment = relationship("Shipment", back_populates="scans")
    detections = relationship("Detection", back_populates="scan", cascade="all, delete-orphan")


class Detection(Base):
    __tablename__ = "detections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scan_id = Column(UUID(as_uuid=True), ForeignKey("scans.id", ondelete="CASCADE"), nullable=False)
    item_label = Column(Text, nullable=False)
    confidence = Column(Numeric, nullable=False)
    bbox_x = Column(Numeric, nullable=False)
    bbox_y = Column(Numeric, nullable=False)
    bbox_width = Column(Numeric, nullable=False)
    bbox_height = Column(Numeric, nullable=False)
    is_prohibited = Column(Boolean, nullable=False, default=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    scan = relationship("Scan", back_populates="detections")


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id = Column(UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False)
    scan_id = Column(UUID(as_uuid=True), ForeignKey("scans.id", ondelete="CASCADE"))
    risk_level = Column(Text, nullable=False)
    risk_score = Column(Numeric, nullable=False)
    reasons = Column(JSONB, nullable=False, default=list)
    inconsistencies = Column(JSONB, nullable=False, default=list)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    shipment = relationship("Shipment", back_populates="risk_assessments")


class InspectionHistory(Base):
    __tablename__ = "inspection_history"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id = Column(UUID(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False)
    officer_id = Column(UUID(as_uuid=True), ForeignKey("officers.id"))
    decision = Column(Text, nullable=False)
    notes = Column(Text)
    decided_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
