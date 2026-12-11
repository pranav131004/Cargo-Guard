import os
import uuid
import logging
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
from app.services.cargo_run_store import (
    get_cargo_run,
    run_as_dict,
    save_cargo_run,
)
from app.services.risk_engine import assess_risk, decide_verdict
from app.services.scan_comparison_service import (
    latest_comparison,
    run_scan_comparison,
)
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


logger = logging.getLogger(__name__)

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
    Upload an X-ray image and run both detection models.

    Model 1:
        Detects prohibited objects.
        Used for risk assessment and final verdict.

    Model 2:
        Detects general cargo items.
        Used for invoice matching.
        Does not change the risk score or verdict.
    """

    try:
        stage = normalize_stage(inspection_stage)
    except InvalidStageError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    shipment = db.query(Shipment).filter(
        Shipment.id == shipment_id
    ).first()

    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")

    try:
        scan_container_id = resolve_container_id(
            db, shipment.id, container_id
        )
    except ContainerNotLinkedError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    # Read uploaded image bytes once.
    image_bytes = await image.read()

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded X-ray image is empty",
        )

    # Optional reference image for SSIM.
    reference_bytes = None

    if reference_image is not None and reference_image.filename:
        reference_bytes = await reference_image.read()

        if not reference_bytes:
            raise HTTPException(
                status_code=400,
                detail="reference_image is empty",
            )

    # -------------------------------------------------
    # MODEL 1: PROHIBITED OBJECT DETECTION
    # -------------------------------------------------

    logger.info("[MODEL1] Starting prohibited-object detection")

    try:
        raw_detections = await run_in_threadpool(
            run_detection,
            image_bytes,
        )

        logger.info(
            "[MODEL1] Completed. Detections: %s",
            len(raw_detections),
        )

    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    except ModelNotAvailableError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Detection model not available: {exc}",
        )

    # -------------------------------------------------
    # MODEL 2: GENERAL CARGO DETECTION
    # -------------------------------------------------

    cargo_run = None

    logger.info(
        "[MODEL2] Starting cargo detection. Enabled: %s | Model: %s",
        bool(settings.cargo_model_path),
        settings.cargo_model_name,
    )

    try:
        cargo_run = await run_in_threadpool(
            run_cargo_detection,
            image_bytes,
        )

        if cargo_run is None:
            logger.warning(
                "[MODEL2] No result returned. "
                "Check CARGO_MODEL_PATH and service configuration."
            )

        else:
            logger.info(
                "[MODEL2] Completed. Status: %s | Detections: %s | Error: %s",
                cargo_run.get("status"),
                len(cargo_run.get("detections") or []),
                cargo_run.get("error"),
            )

    except Exception:
        # Model 2 is supplementary.
        # Its failure must not stop Model 1 inspection.
        logger.exception(
            "[MODEL2] Unexpected error during cargo detection"
        )

        cargo_run = {
            "status": "failed",
            "model_name": settings.cargo_model_name or "Model 2",
            "class_names": [],
            "categories": [],
            "detections": [],
            "error": "Unexpected Model 2 inference error",
        }

    # -------------------------------------------------
    # UPLOAD IMAGE TO STORAGE
    # -------------------------------------------------

    ext = os.path.splitext(image.filename or "")[1] or ".jpg"
    filename = f"{uuid.uuid4()}{ext}"

    storage_path = upload_file(
        image_bytes,
        filename,
        content_type=image.content_type or "image/jpeg",
    )

    # -------------------------------------------------
    # CREATE SCAN
    # -------------------------------------------------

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

    logger.info("[SCAN] Created scan: %s", scan.id)

    # -------------------------------------------------
    # SAVE MODEL 1 DETECTIONS
    # -------------------------------------------------

    detection_rows = []

    for detection in raw_detections:
        row = Detection(
            scan_id=scan.id,
            **detection,
        )

        db.add(row)
        detection_rows.append(row)

    # -------------------------------------------------
    # SAVE MODEL 2 RESULTS
    # -------------------------------------------------

    cargo_saved = False

    if cargo_run is not None:
        try:
            cargo_saved = save_cargo_run(
                db,
                scan.id,
                cargo_run,
            )

            logger.info(
                "[MODEL2 SAVE] Scan ID: %s | Status: %s | "
                "Detection count: %s | Saved: %s",
                scan.id,
                cargo_run.get("status"),
                len(cargo_run.get("detections") or []),
                cargo_saved,
            )

        except Exception:
            logger.exception(
                "[MODEL2 SAVE] Unexpected database save error for scan %s",
                scan.id,
            )

    else:
        logger.warning(
            "[MODEL2 SAVE] Skipped because cargo_run is None. Scan: %s",
            scan.id,
        )

    # -------------------------------------------------
    # RISK ASSESSMENT
    # Model 1 ONLY. Model 2 does not change the verdict.
    # -------------------------------------------------

    level, score, reasons, inconsistencies = assess_risk(
        raw_detections,
        shipment.declared_category,
        shipment.declared_weight_kg,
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

    # -------------------------------------------------
    # SSIM COMPARISON
    # -------------------------------------------------

    ssim_comparison = await run_in_threadpool(
        run_scan_comparison,
        db,
        scan,
        image_bytes,
        reference_bytes,
    )

    # -------------------------------------------------
    # FINAL DATABASE COMMIT
    # -------------------------------------------------

    scan.status = "completed"
    scan.processed_at = datetime.utcnow()

    try:
        db.flush()

        logger.info(
            "[DATABASE] Pending scan, detections, risk and Model 2 "
            "changes flushed. Scan: %s",
            scan.id,
        )

        db.commit()

        logger.info(
            "[DATABASE] Final commit successful. Scan: %s | "
            "Model 2 save returned: %s",
            scan.id,
            cargo_saved,
        )

    except Exception:
        db.rollback()

        logger.exception(
            "[DATABASE] Final transaction failed for scan %s",
            scan.id,
        )

        raise HTTPException(
            status_code=500,
            detail="Could not save the scan results to the database.",
        )

    db.refresh(scan)
    db.refresh(risk)

    for row in detection_rows:
        db.refresh(row)

    # -------------------------------------------------
    # FINAL VERDICT
    # Model 1 ONLY.
    # -------------------------------------------------

    verdict, verdict_reason = decide_verdict(
        raw_detections,
        level,
        settings.verdict_suspicious_confidence,
    )

    explanation = explain_risk(
        raw_detections,
        shipment.declared_category,
        shipment.declared_weight_kg,
    )

    logger.info(
        "[SCAN COMPLETE] Scan: %s | Model 1 detections: %s | "
        "Model 2 detections: %s | Verdict: %s",
        scan.id,
        len(raw_detections),
        len((cargo_run or {}).get("detections") or []),
        verdict,
    )

    # -------------------------------------------------
    # FINAL RESPONSE
    # -------------------------------------------------

    return AnalysisResult(
        scan=scan,
        explanation=explanation,
        detections=detection_rows,
        risk_assessment=risk,
        shipment=shipment,
        verdict=verdict,
        verdict_reason=verdict_reason,
        ssim_comparison=ssim_comparison,
        invoice_comparison=comparison_for_scan(
            db,
            shipment,
            raw_detections,
            cargo_run,
        ),
        cargo_detections=cargo_run,
    )


@router.get("/{scan_id}/results", response_model=AnalysisResult)
def get_scan_results(
    scan_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    scan = db.query(Scan).filter(
        Scan.id == scan_id
    ).first()

    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    shipment = db.query(Shipment).filter(
        Shipment.id == scan.shipment_id
    ).first()

    detections = db.query(Detection).filter(
        Detection.scan_id == scan.id
    ).all()

    cargo_run = get_cargo_run(db, scan.id)

    risk = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.scan_id == scan.id)
        .order_by(RiskAssessment.created_at.desc())
        .first()
    )

    if not risk:
        raise HTTPException(
            status_code=404,
            detail="Risk assessment not found for this scan",
        )

    verdict, verdict_reason = decide_verdict(
        detections,
        risk.risk_level,
        settings.verdict_suspicious_confidence,
    )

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
        invoice_comparison=comparison_for_scan(
            db,
            shipment,
            detections,
            cargo_run,
        ),
        cargo_detections=run_as_dict(cargo_run),
    )


@router.get("/{scan_id}/comparison", response_model=InvoiceComparisonOut)
def get_invoice_comparison(
    scan_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_officer: Officer = Depends(get_current_officer),
):
    """
    Compare invoice contents with Model 1 and Model 2 detections.

    Model 2 contributes general cargo information.
    Model 1 contributes prohibited-object information.

    Invoice comparison does not change the risk score or verdict.
    """

    scan = db.query(Scan).filter(
        Scan.id == scan_id
    ).first()

    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    shipment = db.query(Shipment).filter(
        Shipment.id == scan.shipment_id
    ).first()

    row = get_invoice(db, scan.shipment_id)

    if row is None:
        return InvoiceComparisonOut(
            status="no_invoice",
            notes=[
                "No invoice saved for this shipment. "
                "Use PUT /shipments/{id}/invoice first."
            ],
        )

    detections = db.query(Detection).filter(
        Detection.scan_id == scan.id
    ).all()

    return compare_scan_with_invoice(
        invoice_from_row(row),
        detections,
        shipment.declared_weight_kg if shipment else None,
        get_cargo_run(db, scan.id),
    )