
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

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
from app.schemas.schemas import SensorReadingCreate, SensorReadingOut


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
