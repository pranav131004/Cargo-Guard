
import uuid

from sqlalchemy import (
    Column,
    String,
    Text,
    Numeric,
    Boolean,
    Integer,
    ForeignKey,
    TIMESTAMP,
    func,
    CheckConstraint,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.database import Base


# =====================================================
# OFFICERS
# =====================================================

class Officer(Base):
    __tablename__ = "officers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name = Column(Text, nullable=False)
    email = Column(Text, unique=True, nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(Text, nullable=False, default="officer")
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


# =====================================================
# SHIPMENTS
# =====================================================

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

    scans = relationship(
        "Scan",
        back_populates="shipment",
        cascade="all, delete-orphan"
    )

    risk_assessments = relationship(
        "RiskAssessment",
        back_populates="shipment",
        cascade="all, delete-orphan"
    )

    sensor_readings = relationship(
        "SensorReading",
        back_populates="shipment"
    )

    container_assignments = relationship(
        "ContainerShipment",
        back_populates="shipment"
    )


# =====================================================
# CONTAINERS
# =====================================================

class Container(Base):
    __tablename__ = "containers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    container_number = Column(Text, unique=True, nullable=False)
    container_type = Column(Text, default="standard")
    seal_number = Column(Text)

    status = Column(Text, nullable=False, default="registered")

    monitoring_mode = Column(Text, nullable=False, default="simulated")

    current_latitude = Column(Numeric)
    current_longitude = Column(Numeric)

    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    assignments = relationship(
        "ContainerShipment",
        back_populates="container"
    )

    devices = relationship(
        "IoTDevice",
        back_populates="container"
    )

    sensor_readings = relationship(
        "SensorReading",
        back_populates="container"
    )

    digital_twin = relationship(
        "DigitalTwinState",
        back_populates="container",
        uselist=False
    )

    __table_args__ = (
        CheckConstraint(
            "monitoring_mode IN ('real', 'simulated')",
            name="ck_container_monitoring_mode"
        ),
    )


# =====================================================
# CONTAINER-SHIPMENT ASSIGNMENT HISTORY
# =====================================================

class ContainerShipment(Base):
    __tablename__ = "container_shipments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    container_id = Column(
        UUID(as_uuid=True),
        ForeignKey("containers.id"),
        nullable=False
    )

    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id"),
        nullable=False
    )

    assigned_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    released_at = Column(TIMESTAMP(timezone=True))

    assignment_status = Column(
        Text,
        nullable=False,
        default="active"
    )

    container = relationship(
        "Container",
        back_populates="assignments"
    )

    shipment = relationship(
        "Shipment",
        back_populates="container_assignments"
    )

    __table_args__ = (
        CheckConstraint(
            "assignment_status IN ('active', 'completed')",
            name="ck_container_assignment_status"
        ),
    )


# =====================================================
# IOT DEVICES
# =====================================================

class IoTDevice(Base):
    __tablename__ = "iot_devices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    device_id = Column(Text, unique=True, nullable=False)

    container_id = Column(
        UUID(as_uuid=True),
        ForeignKey("containers.id")
    )

    device_type = Column(Text, nullable=False, default="ESP32")

    connection_status = Column(
        Text,
        nullable=False,
        default="offline"
    )

    last_seen_at = Column(TIMESTAMP(timezone=True))

    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    container = relationship(
        "Container",
        back_populates="devices"
    )

    sensor_readings = relationship(
        "SensorReading",
        back_populates="iot_device"
    )


# =====================================================
# SCANS
# =====================================================

class Scan(Base):
    __tablename__ = "scans"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False
    )

    image_path = Column(Text, nullable=False)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("officers.id"))
    status = Column(Text, nullable=False, default="processing")
    uploaded_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    processed_at = Column(TIMESTAMP(timezone=True))

    # Lifecycle stage: BASELINE_INSPECTION, DESTINATION_INSPECTION or NULL
    # (NULL = scan uploaded without a stage, old behaviour).
    # Needs migration_inspection_stages.sql on an existing database.
    inspection_stage = Column(Text)

    # Container that carried the shipment when this scan was taken
    # (from the shipment's container assignment). NULL if none.
    container_id = Column(
        UUID(as_uuid=True),
        ForeignKey("containers.id", ondelete="SET NULL", name="fk_scans_container_id"),
    )

    shipment = relationship("Shipment", back_populates="scans")

    detections = relationship(
        "Detection",
        back_populates="scan",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "inspection_stage IS NULL OR inspection_stage IN "
            "('BASELINE_INSPECTION', 'DESTINATION_INSPECTION')",
            name="ck_scans_inspection_stage",
        ),
    )


# =====================================================
# DETECTIONS
# =====================================================

class Detection(Base):
    __tablename__ = "detections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False
    )

    item_label = Column(Text, nullable=False)
    confidence = Column(Numeric, nullable=False)
    bbox_x = Column(Numeric, nullable=False)
    bbox_y = Column(Numeric, nullable=False)
    bbox_width = Column(Numeric, nullable=False)
    bbox_height = Column(Numeric, nullable=False)
    is_prohibited = Column(Boolean, nullable=False, default=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    scan = relationship("Scan", back_populates="detections")


# =====================================================
# RISK ASSESSMENTS
# =====================================================

class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False
    )

    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE")
    )

    risk_level = Column(Text, nullable=False)
    risk_score = Column(Numeric, nullable=False)
    reasons = Column(JSONB, nullable=False, default=list)
    inconsistencies = Column(JSONB, nullable=False, default=list)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    shipment = relationship("Shipment", back_populates="risk_assessments")


# =====================================================
# INSPECTION HISTORY
# =====================================================

class InspectionHistory(Base):
    __tablename__ = "inspection_history"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False
    )

    officer_id = Column(UUID(as_uuid=True), ForeignKey("officers.id"))
    decision = Column(Text, nullable=False)
    notes = Column(Text)
    decided_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


# =====================================================
# SENSOR READINGS
# =====================================================

class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Existing shipment association retained
    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False
    )

    # New container association
    container_id = Column(
        UUID(as_uuid=True),
        ForeignKey("containers.id")
    )

    # Existing device ID retained
    device_id = Column(Text)

    # New registered device association
    iot_device_id = Column(
        UUID(as_uuid=True),
        ForeignKey("iot_devices.id")
    )

    temperature_c = Column(Numeric)
    humidity_percent = Column(Numeric)

    door_open = Column(Boolean)

    latitude = Column(Numeric)
    longitude = Column(Numeric)

    vibration_level = Column(Numeric)

    # Tilt from the ESP32 (degrees, or 1/0 from a simple tilt switch).
    # Needs migration_sensor_tilt.sql on an existing database.
    tilt = Column(Numeric)

    # Raw MPU6050 values sent by the device (accelerometer m/s^2, gyroscope
    # degrees/second) and whether the GPS had a fix. vibration_level and tilt
    # are calculated from accel_* by the backend (app/services/sensor_imu.py).
    # Needs migration_sensor_imu.sql on an existing database.
    accel_x = Column(Numeric)
    accel_y = Column(Numeric)
    accel_z = Column(Numeric)
    gyro_x = Column(Numeric)
    gyro_y = Column(Numeric)
    gyro_z = Column(Numeric)
    gps_valid = Column(Boolean)

    data_source = Column(
        Text,
        nullable=False,
        default="legacy"
    )

    data_quality = Column(
        Text,
        nullable=False,
        default="unverified"
    )

    recorded_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    shipment = relationship(
        "Shipment",
        back_populates="sensor_readings"
    )

    container = relationship(
        "Container",
        back_populates="sensor_readings"
    )

    iot_device = relationship(
        "IoTDevice",
        back_populates="sensor_readings"
    )


# =====================================================
# DIGITAL TWIN
# =====================================================

class DigitalTwinState(Base):
    __tablename__ = "digital_twin_states"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    container_id = Column(
        UUID(as_uuid=True),
        ForeignKey("containers.id"),
        unique=True,
        nullable=False
    )

    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id")
    )

    physical_status = Column(Text, default="unknown")

    cargo_layout = Column(
        JSONB,
        nullable=False,
        default=dict
    )

    inspection_status = Column(Text, default="pending")

    latest_scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id")
    )

    risk_level = Column(Text, default="unknown")

    last_updated_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    container = relationship(
        "Container",
        back_populates="digital_twin"
    )

    shipment = relationship("Shipment")
    latest_scan = relationship("Scan")


# =====================================================
# SSIM SCAN COMPARISONS
# =====================================================

class ScanComparison(Base):
    """
    SSIM comparison of a scan against a reference scan/image.
    Supporting evidence only: it never decides the verdict by itself.
    """
    __tablename__ = "scan_comparisons"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Earlier scan used as reference (null when an image was uploaded instead)
    reference_scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="SET NULL"),
    )
    reference_source = Column(Text, nullable=False)  # "uploaded" | "previous_scan" | "baseline_scan"
    status = Column(Text, nullable=False)            # "success" | "failed"
    ssim_score = Column(Numeric)
    similarity_percentage = Column(Numeric)
    changed_region_count = Column(Integer)
    difference_regions = Column(JSONB, nullable=False, default=list)
    was_resized = Column(Boolean)
    highlighted_image_path = Column(Text)
    difference_map_path = Column(Text)
    error_message = Column(Text)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


# =====================================================
# SHIPMENT INVOICE (one per shipment)
# =====================================================

class ShipmentInvoice(Base):
    """
    Commercial invoice for a shipment, typed in by an officer or produced
    by the OCR + Mistral step. Items are stored as given (name or
    description, optional quantity / weight / unit).
    """
    __tablename__ = "shipment_invoices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    invoice_number = Column(Text)
    invoice_date = Column(Text)
    items = Column(JSONB, nullable=False, default=list)
    source = Column(Text, nullable=False, default="manual")  # manual | ocr
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())


# =====================================================
# SENSOR EVENTS (in-transit security event history)
# =====================================================

class SensorEvent(Base):
    """
    An event found in a shipment's sensor readings (door opening, limit
    broken, data gap, long stop). Evidence only, never proof of tampering.

    Rows are never deleted by the application. Re-processing the same
    readings finds the same event_key and does not create a duplicate; it
    may only EXTEND an event (later end, more supporting readings, higher
    peak). Officer acknowledgements are stored separately in
    sensor_event_acknowledgements, so the original evidence is untouched.
    Needs migration_sensor_events.sql on an existing database.
    """
    __tablename__ = "sensor_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # "<event_type>:<shipment_id>:<anchor_reading_id>" - unique, stops duplicates
    event_key = Column(Text, nullable=False)

    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
    )
    container_id = Column(
        UUID(as_uuid=True),
        ForeignKey("containers.id", ondelete="SET NULL"),
    )
    # Reading that started the event (kept even if the reading is deleted)
    anchor_reading_id = Column(UUID(as_uuid=True), nullable=False)

    event_type = Column(Text, nullable=False)
    severity = Column(Text, nullable=False)  # ALERT | REVIEW
    started_at = Column(TIMESTAMP(timezone=True), nullable=False)
    ended_at = Column(TIMESTAMP(timezone=True))
    latitude = Column(Numeric)
    longitude = Column(Numeric)
    peak_value = Column(Numeric)
    message = Column(Text, nullable=False)
    details = Column(JSONB, nullable=False, default=dict)
    # Supporting evidence: ids of all readings + a copy of their values
    reading_ids = Column(JSONB, nullable=False, default=list)
    readings = Column(JSONB, nullable=False, default=list)

    detected_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("event_key", name="uq_sensor_events_event_key"),
        CheckConstraint(
            "event_type IN ('DOOR_OPEN', 'HIGH_VIBRATION', 'HIGH_TILT', "
            "'TEMPERATURE_ALERT', 'HUMIDITY_ALERT', 'DATA_GAP', 'LONG_STOP')",
            name="ck_sensor_events_type",
        ),
        CheckConstraint(
            "severity IN ('ALERT', 'REVIEW')",
            name="ck_sensor_events_severity",
        ),
    )


class SensorEventAcknowledgement(Base):
    """
    An officer's note on a sensor event. Append-only: a new row for every
    acknowledgement, nothing is overwritten.
      ACKNOWLEDGED - officer has seen and reviewed the event
      AUTHORISED   - door opening was authorised (DOOR_OPEN only, remarks required)
    """
    __tablename__ = "sensor_event_acknowledgements"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id = Column(
        UUID(as_uuid=True),
        ForeignKey("sensor_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    officer_id = Column(UUID(as_uuid=True), ForeignKey("officers.id"), nullable=False)
    action = Column(Text, nullable=False)
    remarks = Column(Text)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "action IN ('ACKNOWLEDGED', 'AUTHORISED')",
            name="ck_sensor_event_ack_action",
        ),
        CheckConstraint(
            "action <> 'AUTHORISED' OR length(trim(coalesce(remarks, ''))) >= 3",
            name="ck_sensor_event_ack_authorised_remarks",
        ),
    )


# =====================================================
# MODEL 2 RUNS (general cargo items, one row per scan)
# =====================================================

class CargoModelRun(Base):
    """
    Output of Model 2 (general cargo items) for one scan. Kept apart from
    `detections` (Model 1, prohibited items) so the risk score, verdict and
    baseline/destination diff never see it. Used only for invoice matching.
    """
    __tablename__ = "cargo_model_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scan_id = Column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    status = Column(Text, nullable=False)                        # "completed" | "failed"
    model_name = Column(Text, nullable=False)
    class_names = Column(JSONB, nullable=False, default=list)    # the model's own class names
    categories = Column(JSONB, nullable=False, default=list)     # invoice categories it can see
    detections = Column(JSONB, nullable=False, default=list)     # boxes, same shape as detections + canonical_name
    error_message = Column(Text)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("status IN ('completed', 'failed')", name="ck_cargo_model_runs_status"),
    )
