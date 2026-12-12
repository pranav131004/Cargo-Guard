
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_officer
from app.services.container_status import container_statuses
from app.services.digital_twin import build_live_view
from app.database import get_db

from app.models.models import (
    Officer,
    Container,
    ContainerShipment,
    Shipment,
    IoTDevice,
    DigitalTwinState,
)

from app.schemas.schemas import (
    ContainerCreate,
    ContainerListOut,
    ContainerOut,
    ContainerDetailOut,
    ContainerAssignmentCreate,
    ContainerAssignmentOut,
    IoTDeviceCreate,
    IoTDeviceMove,
    IoTDeviceOut,
)


router = APIRouter(
    prefix="/containers",
    tags=["container management"]
)


# =====================================================
# REGISTER CONTAINER
# =====================================================

@router.post("", response_model=ContainerOut, status_code=201)
def create_container(
    payload: ContainerCreate,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    existing = (
        db.query(Container)
        .filter(
            Container.container_number == payload.container_number
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Container number already exists"
        )

    container = Container(**payload.model_dump())

    db.add(container)
    db.flush()

    # Create initial Digital Twin state
    twin = DigitalTwinState(
        container_id=container.id,
        physical_status="unknown",
        cargo_layout={},
        inspection_status="pending",
        risk_level="unknown",
    )

    db.add(twin)

    try:
        db.commit()
        db.refresh(container)
    except Exception:
        db.rollback()
        raise

    return container


# =====================================================
# LIST ALL CONTAINERS
# =====================================================

@router.get("", response_model=list[ContainerListOut])
def list_containers(
    include_status: bool = Query(
        False,
        description="Add each container's live status (devices ONLINE / STALE / OFFLINE, "
                    "latest reading, last known location, active shipment, inspection stage)",
    ),
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    containers = (
        db.query(Container)
        .order_by(Container.created_at.desc())
        .all()
    )
    if not include_status:
        return containers
    live = container_statuses(db, containers)
    return [
        {**ContainerOut.model_validate(c).model_dump(), "live": live.get(c.id)}
        for c in containers
    ]


# =====================================================
# REGISTER IOT DEVICE
# =====================================================

@router.post(
    "/devices",
    response_model=IoTDeviceOut,
    status_code=201
)
def register_iot_device(
    payload: IoTDeviceCreate,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    existing = (
        db.query(IoTDevice)
        .filter(
            IoTDevice.device_id == payload.device_id
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Device already exists"
        )

    if payload.container_id is not None:
        container = (
            db.query(Container)
            .filter(Container.id == payload.container_id)
            .first()
        )

        if not container:
            raise HTTPException(
                status_code=404,
                detail="Container not found. Verify the container ID."
            )

    device = IoTDevice(**payload.model_dump())

    db.add(device)

    try:
        db.commit()
        db.refresh(device)
    except Exception:
        db.rollback()
        raise

    return device


# =====================================================
# LIST IOT DEVICES
# =====================================================

@router.get(
    "/devices",
    response_model=list[IoTDeviceOut]
)
def list_iot_devices(
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    return (
        db.query(IoTDevice)
        .order_by(IoTDevice.created_at.desc())
        .all()
    )


# =====================================================
# MOVE AN IOT DEVICE TO ANOTHER CONTAINER
# =====================================================

@router.patch(
    "/devices/{device_id}",
    response_model=IoTDeviceOut,
)
def move_iot_device(
    device_id: str,
    payload: IoTDeviceMove,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Link a registered device (e.g. ESP32-01) to another container. Its next
    readings are stored for the new container and that container's active
    shipment. Readings already stored keep the container they were recorded
    for, so the old container's history is unchanged.
    """
    device = db.query(IoTDevice).filter(IoTDevice.device_id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="IoT device not found")

    container = db.query(Container).filter(Container.id == payload.container_id).first()
    if not container:
        raise HTTPException(status_code=404, detail="Container not found. Verify the container ID.")

    if device.container_id == container.id:
        return device

    device.container_id = container.id
    try:
        db.commit()
        db.refresh(device)
    except Exception:
        db.rollback()
        raise
    return device


# =====================================================
# ASSIGN SHIPMENT TO CONTAINER
# =====================================================

@router.post(
    "/{container_id}/assign",
    response_model=ContainerAssignmentOut,
    status_code=201
)
def assign_shipment(
    container_id: uuid.UUID,
    payload: ContainerAssignmentCreate,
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

    active_assignment = (
        db.query(ContainerShipment)
        .filter(
            ContainerShipment.container_id == container_id,
            ContainerShipment.released_at.is_(None)
        )
        .first()
    )

    if active_assignment:
        raise HTTPException(
            status_code=400,
            detail="Container already has an active shipment"
        )

    assignment = ContainerShipment(
        container_id=container_id,
        shipment_id=payload.shipment_id,
        assignment_status="active"
    )

    db.add(assignment)

    twin = (
        db.query(DigitalTwinState)
        .filter(
            DigitalTwinState.container_id == container_id
        )
        .first()
    )

    if twin:
        twin.shipment_id = payload.shipment_id
        twin.last_updated_at = func.now()

    try:
        db.commit()
        db.refresh(assignment)
    except Exception:
        db.rollback()
        raise

    return assignment


# =====================================================
# RELEASE SHIPMENT FROM CONTAINER
# =====================================================

@router.post(
    "/{container_id}/release",
    response_model=ContainerAssignmentOut
)
def release_shipment(
    container_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    assignment = (
        db.query(ContainerShipment)
        .filter(
            ContainerShipment.container_id == container_id,
            ContainerShipment.released_at.is_(None)
        )
        .first()
    )

    if not assignment:
        raise HTTPException(
            status_code=404,
            detail="No active shipment assignment found"
        )

    assignment.released_at = datetime.now(timezone.utc)
    assignment.assignment_status = "completed"

    twin = (
        db.query(DigitalTwinState)
        .filter(
            DigitalTwinState.container_id == container_id
        )
        .first()
    )

    if twin:
        twin.shipment_id = None
        twin.last_updated_at = func.now()

    try:
        db.commit()
        db.refresh(assignment)
    except Exception:
        db.rollback()
        raise

    return assignment


# =====================================================
# CONTAINER ASSIGNMENT HISTORY
# =====================================================

@router.get(
    "/{container_id}/history",
    response_model=list[ContainerAssignmentOut]
)
def get_container_history(
    container_id: uuid.UUID,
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
        db.query(ContainerShipment)
        .filter(
            ContainerShipment.container_id == container_id
        )
        .order_by(ContainerShipment.assigned_at.desc())
        .all()
    )


# =====================================================
# GET DIGITAL TWIN STATE
# =====================================================

@router.get("/{container_id}/digital-twin")
def get_digital_twin(
    container_id: uuid.UUID,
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

    twin = (
        db.query(DigitalTwinState)
        .filter(
            DigitalTwinState.container_id == container_id
        )
        .first()
    )

    if not twin:
        raise HTTPException(
            status_code=404,
            detail="Digital Twin state not found"
        )

    return {
        "id": str(twin.id),
        "container_id": str(container.id),
        "container_number": container.container_number,
        "monitoring_mode": container.monitoring_mode,
        "shipment_id": (
            str(twin.shipment_id)
            if twin.shipment_id else None
        ),
        "physical_status": twin.physical_status,
        "cargo_layout": twin.cargo_layout or {},
        "inspection_status": twin.inspection_status,
        "latest_scan_id": (
            str(twin.latest_scan_id)
            if twin.latest_scan_id else None
        ),
        "risk_level": twin.risk_level,
        "last_updated_at": twin.last_updated_at,
        # Live sensor view (added; the fields above are unchanged)
        **build_live_view(db, container),
    }


# =====================================================
# GET ONE CONTAINER WITH DETAILS
# KEEP THIS DYNAMIC ROUTE LAST
# =====================================================

@router.get(
    "/{container_id}",
    response_model=ContainerDetailOut
)
def get_container(
    container_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    container = (
        db.query(Container)
        .options(
            joinedload(Container.assignments),
            joinedload(Container.devices),
        )
        .filter(Container.id == container_id)
        .first()
    )

    if not container:
        raise HTTPException(
            status_code=404,
            detail="Container not found"
        )

    return container

