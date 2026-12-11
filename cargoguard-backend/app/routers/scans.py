import os
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Detection, Officer, RiskAssessment, Scan, Shipment
from app.schemas.schemas import AnalysisResult
from app.services.explanation_service import detections_as_dicts, explain_risk
from app.services.detection_service import (
    InvalidImageError,
    ModelNotAvailableError,
    run_detection,
)
from app.core.config import settings
from app.services.cargo_detection_service import run_cargo_detection
from app.services.cargo_run_store import get_cargo_run, run_as_dict, save_cargo_run
from app.services.risk_engine import assess_risk, decide_verdict
from app.services.scan_comparison_service import latest_comparison, run_scan_comparison
from app.services.inspection_stages import (
    ContainerNotLinkedError,
    InvalidStageError,
    normalize_stage,
    resolve_container_id,
)
from app.services.invoice_store import (
    compare_scan_with_invoice,
    comparison_for_scan,
    get_invoice,
    invoice_from_row,
)
from app.schemas.invoice import InvoiceComparisonOut
from app.services.storage_service import upload_file

router = APIRouter(prefix="/scans", tags=["scans"])


@router.post("/upload", response_model=AnalysisResult, status_code=201)
async def upload_scan(
    shipment_id: uuid.UUID = Form(...),
    image: UploadFile = File(...),
    reference_image: Optional[UploadFile] = File(None),
    inspection_stage: Optional[str] = Form(None),
    container_id: Optional[uuid.UUID] = Form(None),
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Uploads an X-ray image for a shipment, runs YOLOv8 detection on it,
    computes a risk assessment, and returns everything the Analyze.jsx page
    needs in a single response.

    Optional lifecycle fields:
    - inspection_stage: BASELINE_INSPECTION (first scan, at packing) or
      DESTINATION_INSPECTION (scan on arrival). A destination scan is SSIM-
      compared with the shipment's FIRST baseline scan. Leave empty for the
      old behaviour.
    - container_id: the container this scan belongs to. Must be assigned to
      this shipment. If empty, the shipment's active (or latest) container
      assignment is used.

    Detection runs BEFORE the image is stored or any DB row is written, so a
    bad image (400) or a missing model (503) leaves nothing half-saved.
    """
    try:
        stage = normalize_stage(inspection_stage)
    except InvalidStageError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")

    try:
        scan_container_id = resolve_container_id(db, shipment.id, container_id)
    except ContainerNotLinkedError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    image_bytes = await image.read()

    # Optional reference image for the SSIM comparison (e.g. the origin scan).
    reference_bytes = None
    if reference_image is not None and reference_image.filename:
        reference_bytes = await reference_image.read()
        if not reference_bytes:
            raise HTTPException(status_code=400, detail="reference_image is empty")

    # Run YOLOv8 on the actual image bytes (not the storage path).
    # Inference is CPU/GPU heavy, so run it in a worker thread.
    try:
        raw_detections = await run_in_threadpool(run_detection, image_bytes)
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ModelNotAvailableError as exc:
        raise HTTPException(status_code=503, detail=f"Detection model not available: {exc}")

    # Model 2 (general cargo items) runs ALONGSIDE YOLO, only when
    # CARGO_MODEL_PATH is set. It never raises and never changes the risk
    # score or verdict; it only feeds the invoice comparison.
    cargo_run = await run_in_threadpool(run_cargo_detection, image_bytes)

    # Upload image to Supabase Storage instead of local disk
    ext = os.path.splitext(image.filename or "")[1] or ".jpg"
    filename = f"{uuid.uuid4()}{ext}"
    storage_path = upload_file(image_bytes, filename, content_type=image.content_type or "image/jpeg")

    scan = Scan(
        shipment_id=shipment.id,
        image_path=storage_path,
        uploaded_by=current_officer.id,
        status="processing",
        inspection_stage=stage,
        container_id=scan_container_id,
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)

    detection_rows = []
    for d in raw_detections:
        row = Detection(scan_id=scan.id, **d)
        db.add(row)
        detection_rows.append(row)
    save_cargo_run(db, scan.id, cargo_run)

    # Run risk engine
    level, score, reasons, inconsistencies = assess_risk(
        raw_detections, shipment.declared_category, shipment.declared_weight_kg
    )
    risk = RiskAssessment(
        shipment_id=shipment.id,
        scan_id=scan.id,
        risk_level=level,
        risk_score=score,
        reasons=reasons,
        inconsistencies=inconsistencies,
    )
    db.add(risk)

    # SSIM comparison with a reference scan (supporting evidence only;
    # never fails the upload and never changes the risk score or verdict).
    ssim_comparison = await run_in_threadpool(
        run_scan_comparison, db, scan, image_bytes, reference_bytes
    )

    scan.status = "completed"
    scan.processed_at = datetime.utcnow()

    db.commit()
    db.refresh(scan)
    db.refresh(risk)
    for row in detection_rows:
        db.refresh(row)

    verdict, verdict_reason = decide_verdict(
        raw_detections, level, settings.verdict_suspicious_confidence
    )

    explanation = explain_risk(
        raw_detections, shipment.declared_category, shipment.declared_weight_kg
    )

    return AnalysisResult(
        scan=scan,
        explanation=explanation,
        detections=detection_rows,
        risk_assessment=risk,
        shipment=shipment,
        verdict=verdict,
        verdict_reason=verdict_reason,
        ssim_comparison=ssim_comparison,
        invoice_comparison=comparison_for_scan(db, shipment, raw_detections, cargo_run),
        cargo_detections=cargo_run,
    )


@router.get("/{scan_id}/results", response_model=AnalysisResult)
def get_scan_results(
    scan_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    scan = db.query(Scan).filter(Scan.id == scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    shipment = db.query(Shipment).filter(Shipment.id == scan.shipment_id).first()
    detections = db.query(Detection).filter(Detection.scan_id == scan.id).all()
    cargo_run = get_cargo_run(db, scan.id)
    risk = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.scan_id == scan.id)
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )
    if not risk:
        raise HTTPException(status_code=404, detail="Risk assessment not found for this scan")

    verdict, verdict_reason = decide_verdict(
        detections, risk.risk_level, settings.verdict_suspicious_confidence
    )

    # Recomputed from the saved detections and the shipment's current
    # declaration (same rules as at upload time).
    explanation = explain_risk(
        detections_as_dicts(detections),
        shipment.declared_category if shipment else None,
        shipment.declared_weight_kg if shipment else None,
    )
    if abs(explanation.risk_score - float(risk.risk_score)) > 0.05:
        explanation.note += (
            " The shipment declaration changed after this scan, so this "
            "explanation may not match the saved risk score."
        )

    return AnalysisResult(
        scan=scan,
        explanation=explanation,
        detections=detections,
        risk_assessment=risk,
        shipment=shipment,
        verdict=verdict,
        verdict_reason=verdict_reason,
        ssim_comparison=latest_comparison(db, scan.id),
        invoice_comparison=comparison_for_scan(db, shipment, detections, cargo_run),
        cargo_detections=run_as_dict(cargo_run),
    )


@router.get("/{scan_id}/comparison", response_model=InvoiceComparisonOut)
def get_invoice_comparison(
    scan_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Compare the shipment's invoice with this scan's saved YOLO detections
    (plus Model 2's, when Model 2 ran on this scan).
    Always computed from the current invoice, so it reflects later edits.
    Does not change the risk score or verdict.
    """
    scan = db.query(Scan).filter(Scan.id == scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    shipment = db.query(Shipment).filter(Shipment.id == scan.shipment_id).first()
    row = get_invoice(db, scan.shipment_id)
    if row is None:
        return InvoiceComparisonOut(
            status="no_invoice",
            notes=["No invoice saved for this shipment. Use PUT /shipments/{id}/invoice first."],
        )
    detections = db.query(Detection).filter(Detection.scan_id == scan.id).all()
    return compare_scan_with_invoice(
        invoice_from_row(row),
        detections,
        shipment.declared_weight_kg if shipment else None,
        get_cargo_run(db, scan.id),
    )
