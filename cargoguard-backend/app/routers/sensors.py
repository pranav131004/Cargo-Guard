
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
)
from app.services.sensor_event_store import process_after_reading
from app.services.sensor_ingestion import (
    SENSOR_COLUMNS,
    prepare_values,
    save_reading,
)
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

    # 4. Prepare sensor reading (shared rules: GPS cleaning, IMU values)
    reading_data = payload.model_dump(
        exclude={"shipment_id"},
        exclude_none=True
    )

    if device:
        reading_data["device_id"] = device.device_id

    sensor_values, _notes = prepare_values(
        {column: reading_data.pop(column, None) for column in SENSOR_COLUMNS}
    )
    reading_data.update(
        {k: v for k, v in sensor_values.items() if v is not None}
    )

    # 5-7. Save the reading and update container, Digital Twin and device
    #      in one commit (shared with POST /sensors/device-readings)
    reading = save_reading(
        db,
        shipment_id=shipment.id,
        container=container,
        device=device,
        reading_fields=reading_data,
        now=now,
    )

    # 8. Store any new sensor events (best effort, never fails the request)
    if settings.sensor_events_auto_process:
        process_after_reading(db, shipment.id, reading)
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
    For the ESP32. Send the X-Device-Key header and the Arduino JSON plus the
    device id, e.g.
    {"device_id": "ESP32-01", "temperature": 28.3, "humidity": 63.2,
     "ax": 0.12, "ay": -0.05, "az": 9.79, "gx": -1.96, "gy": 0.4, "gz": 0.1,
     "door_status": "CLOSED", "gps_valid": false,
     "latitude": null, "longitude": null}

    The container comes from container_id, or from the registered device's
    container when container_id is left out. The reading is linked to that
    container's active shipment. vibration and tilt are calculated from
    ax/ay/az (older payloads may send them ready-made). Missing sensor values
    are stored as empty; at least one is needed.
    """
    now = datetime.now(timezone.utc)

    raw_values = payload.sensor_values()
    if all(v is None for k, v in raw_values.items() if k != "gps_valid"):
        raise HTTPException(status_code=422, detail="Reading has no sensor values")

    # Device (must be registered when given)
    device = None
    if payload.device_id:
        device = db.query(IoTDevice).filter(IoTDevice.device_id == payload.device_id).first()
        if not device:
            raise HTTPException(status_code=404, detail=f"IoT device '{payload.device_id}' is not registered")

    # Container: from container_id, else from the device's registration
    if payload.container_id:
        container = _find_container(db, payload.container_id)
        if not container:
            raise HTTPException(status_code=404, detail=f"Container '{payload.container_id}' not found")
        if device is not None and device.container_id is not None and device.container_id != container.id:
            raise HTTPException(status_code=400, detail="IoT device does not belong to this container")
    else:
        if device.container_id is None:
            raise HTTPException(
                status_code=409,
                detail=f"IoT device '{device.device_id}' is not linked to a container; "
                       "link it or send container_id",
            )
        container = db.query(Container).filter(Container.id == device.container_id).first()
        if not container:
            raise HTTPException(status_code=404, detail="The device's container was not found")

    # Active shipment of that container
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

    values, notes = prepare_values(raw_values)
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

    reading = save_reading(
        db,
        shipment_id=assignment.shipment_id,
        container=container,
        device=device,
        reading_fields=dict(
            container_id=container.id,
            iot_device_id=device.id if device else None,
            device_id=payload.device_id,
            data_source="real",
            data_quality="partial" if missing else "complete",
            recorded_at=payload.recorded_at or now,
            **values,
        ),
        now=now,
    )

    out = DeviceReadingOut(
        reading=reading,
        container_number=container.container_number,
        missing_fields=missing,
        notes=notes,
    )

    # Store any new sensor events (best effort, never fails the request)
    if settings.sensor_events_auto_process:
        process_after_reading(db, assignment.shipment_id, reading)

    return out
