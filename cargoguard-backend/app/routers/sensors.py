
import hmac
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import (
    Officer,
    Shipment,
    Container,
    ContainerShipment,
    IoTDevice,
    SensorReading,
    DigitalTwinState,
)
from app.services.sensor_event_store import process_after_reading
from app.schemas.schemas import (
    DeviceReadingCreate,
    DeviceReadingOut,
    SensorReadingCreate,
    SensorReadingOut,
)


router = APIRouter(
    prefix="/sensors",
    tags=["sensor monitoring"]
)


# =====================================================
# SUBMIT SENSOR READING
# =====================================================

@router.post(
    "/readings",
    response_model=SensorReadingOut,
    status_code=201
)
def create_sensor_reading(
    payload: SensorReadingCreate,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    now = datetime.now(timezone.utc)

    # 1. Validate shipment
    shipment = (
        db.query(Shipment)
        .filter(Shipment.id == payload.shipment_id)
        .first()
    )

    if not shipment:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    container = None
    device = None

    # 2. Validate container
    if payload.container_id is not None:
        container = (
            db.query(Container)
            .filter(Container.id == payload.container_id)
            .first()
        )

        if not container:
            raise HTTPException(
                status_code=404,
                detail="Container not found"
            )

        # Verify active shipment assignment
        assignment = (
            db.query(ContainerShipment)
            .filter(
                ContainerShipment.container_id == container.id,
                ContainerShipment.shipment_id == shipment.id,
                ContainerShipment.released_at.is_(None),
                ContainerShipment.assignment_status == "active",
            )
            .first()
        )

        if not assignment:
            raise HTTPException(
                status_code=409,
                detail="Shipment is not actively assigned to this container"
            )

    # 3. Validate registered IoT device
    if payload.iot_device_id is not None:
        device = (
            db.query(IoTDevice)
            .filter(IoTDevice.id == payload.iot_device_id)
            .first()
        )

        if not device:
            raise HTTPException(
                status_code=404,
                detail="IoT device not found"
            )

        if container is None:
            raise HTTPException(
                status_code=400,
                detail="container_id is required for a registered IoT device"
            )

        if device.container_id != container.id:
            raise HTTPException(
                status_code=400,
                detail="IoT device does not belong to this container"
            )

    # 4. Prepare sensor reading
    reading_data = payload.model_dump(
        exclude={"shipment_id"},
        exclude_none=True
    )

    if device:
        reading_data["device_id"] = device.device_id

    reading = SensorReading(
        shipment_id=shipment.id,
        **reading_data
    )

    db.add(reading)

    # 5. Update container and Digital Twin
    if container:
        if payload.latitude is not None:
            container.current_latitude = payload.latitude

        if payload.longitude is not None:
            container.current_longitude = payload.longitude

        container.updated_at = now

        twin = (
            db.query(DigitalTwinState)
            .filter(
                DigitalTwinState.container_id == container.id
            )
            .first()
        )

        if not twin:
            twin = DigitalTwinState(
                container_id=container.id,
                shipment_id=shipment.id,
                physical_status="unknown",
                cargo_layout={},
                inspection_status="pending",
                risk_level="unknown",
                last_updated_at=now,
            )
            db.add(twin)

        else:
            twin.shipment_id = shipment.id
            twin.last_updated_at = now

        # Update physical status using door sensor
        if payload.door_open is True:
            twin.physical_status = "door_open"

        elif payload.door_open is False:
            twin.physical_status = "door_closed"

    # 6. Update IoT device connectivity
    if device:
        device.connection_status = "online"
        device.last_seen_at = now

    # 7. Save all database changes together
    try:
        db.commit()
        db.refresh(reading)

    except Exception:
        db.rollback()
        raise

    # 8. Store any new sensor events (best effort, never fails the request)
    if settings.sensor_events_auto_process:
        process_after_reading(db, shipment.id)
        db.refresh(reading)

    return reading


# =====================================================
# GET SENSOR READINGS BY SHIPMENT
# =====================================================

@router.get(
    "/shipments/{shipment_id}/readings",
    response_model=list[SensorReadingOut]
)
def get_sensor_readings(
    shipment_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    shipment = (
        db.query(Shipment)
        .filter(Shipment.id == shipment_id)
        .first()
    )

    if not shipment:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    return (
        db.query(SensorReading)
        .filter(SensorReading.shipment_id == shipment_id)
        .order_by(SensorReading.recorded_at.desc())
        .limit(limit)
        .all()
    )


# =====================================================
# GET SENSOR READINGS BY CONTAINER
# =====================================================

@router.get(
    "/containers/{container_id}/readings",
    response_model=list[SensorReadingOut]
)
def get_container_sensor_readings(
    container_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    container = (
        db.query(Container)
        .filter(Container.id == container_id)
        .first()
    )

    if not container:
        raise HTTPException(
            status_code=404,
            detail="Container not found"
        )

    return (
        db.query(SensorReading)
        .filter(SensorReading.container_id == container_id)
        .order_by(SensorReading.recorded_at.desc())
        .limit(limit)
        .all()
    )


# =====================================================
# ESP32 DEVICE READINGS (device key, no officer login)
# =====================================================

def require_device_key(x_device_key: Optional[str] = Header(None)) -> None:
    """ESP32 devices authenticate with the shared DEVICE_API_KEY."""
    if not settings.device_api_key:
        raise HTTPException(
            status_code=503,
            detail="Device readings are switched off: DEVICE_API_KEY is not set on the server",
        )
    if not x_device_key or not hmac.compare_digest(
        x_device_key.encode(), settings.device_api_key.encode()
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Device-Key")


def _find_container(db: Session, ref: str) -> Optional[Container]:
    """Accepts the container number ("CONT-001") or the container UUID."""
    ref = ref.strip()
    try:
        container_uuid = uuid.UUID(ref)
    except ValueError:
        container_uuid = None
    if container_uuid is not None:
        found = db.query(Container).filter(Container.id == container_uuid).first()
        if found:
            return found
    return db.query(Container).filter(Container.container_number == ref).first()


@router.post(
    "/device-readings",
    response_model=DeviceReadingOut,
    status_code=201,
)
def create_device_reading(
    payload: DeviceReadingCreate,
    db: Session = Depends(get_db),
    _: None = Depends(require_device_key),
):
    """
    For the ESP32. Send the X-Device-Key header and JSON like:
    {"container_id": "CONT-001", "device_id": "ESP32-01", "temperature": 24.5,
     "humidity": 60, "latitude": 19.07, "longitude": 72.87,
     "door_status": "CLOSED", "vibration": 0.2, "tilt": 3.5}
    Missing sensor values are stored as empty; at least one is needed.
    """
    now = datetime.now(timezone.utc)

    values = payload.sensor_values()
    missing = [
        name
        for name, column in (
            ("temperature", "temperature_c"),
            ("humidity", "humidity_percent"),
            ("latitude", "latitude"),
            ("longitude", "longitude"),
            ("door_status", "door_open"),
            ("vibration", "vibration_level"),
            ("tilt", "tilt"),
        )
        if values[column] is None
    ]
    if len(missing) == len(values):
        raise HTTPException(status_code=422, detail="Reading has no sensor values")

    container = _find_container(db, payload.container_id)
    if not container:
        raise HTTPException(status_code=404, detail=f"Container '{payload.container_id}' not found")

    device = None
    if payload.device_id:
        device = db.query(IoTDevice).filter(IoTDevice.device_id == payload.device_id).first()
        if not device:
            raise HTTPException(status_code=404, detail=f"IoT device '{payload.device_id}' is not registered")
        if device.container_id is not None and device.container_id != container.id:
            raise HTTPException(status_code=400, detail="IoT device does not belong to this container")

    assignment = (
        db.query(ContainerShipment)
        .filter(
            ContainerShipment.container_id == container.id,
            ContainerShipment.released_at.is_(None),
            ContainerShipment.assignment_status == "active",
        )
        .order_by(ContainerShipment.assigned_at.desc())
        .first()
    )
    if not assignment:
        raise HTTPException(
            status_code=409,
            detail="Container has no active shipment, so the reading cannot be linked",
        )

    reading = SensorReading(
        shipment_id=assignment.shipment_id,
        container_id=container.id,
        iot_device_id=device.id if device else None,
        device_id=payload.device_id,
        data_source="real",
        data_quality="partial" if missing else "complete",
        recorded_at=payload.recorded_at or now,
        **values,
    )
    db.add(reading)

    # Update container position and Digital Twin (only with values we got)
    if values["latitude"] is not None:
        container.current_latitude = values["latitude"]
    if values["longitude"] is not None:
        container.current_longitude = values["longitude"]
    container.updated_at = now

    twin = (
        db.query(DigitalTwinState)
        .filter(DigitalTwinState.container_id == container.id)
        .first()
    )
    if not twin:
        twin = DigitalTwinState(
            container_id=container.id,
            shipment_id=assignment.shipment_id,
            physical_status="unknown",
            cargo_layout={},
            inspection_status="pending",
            risk_level="unknown",
            last_updated_at=now,
        )
        db.add(twin)
    else:
        twin.shipment_id = assignment.shipment_id
        twin.last_updated_at = now

    if values["door_open"] is True:
        twin.physical_status = "door_open"
    elif values["door_open"] is False:
        twin.physical_status = "door_closed"

    if device:
        device.connection_status = "online"
        device.last_seen_at = now

    try:
        db.commit()
        db.refresh(reading)
    except Exception:
        db.rollback()
        raise

    out = DeviceReadingOut(
        reading=reading,
        container_number=container.container_number,
        missing_fields=missing,
    )

    # Store any new sensor events (best effort, never fails the request)
    if settings.sensor_events_auto_process:
        process_after_reading(db, assignment.shipment_id)

    return out
