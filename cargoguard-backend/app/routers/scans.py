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
from app.models.models import (
    Detection,
    Officer,
    RiskAssessment,
    Scan,
    ScanComparison,
    Shipment,
)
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
from app.services.storage_service import delete_file, upload_file


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scans", tags=["scans"])

SCAN_SAVE_ERROR = "Could not save the scan results to the database."


# The failure helpers below receive the scan's id and X-ray path as plain
# values captured right after the scan was first saved. After a failed
# flush/commit or a rollback, SQLAlchemy expires the Scan object, and reading
# its attributes could itself raise and hide the original error.


def _mark_scan_failed(db: Session, scan: Scan, scan_id) -> bool:
    """
    After a rollback, record the scan as "failed" in a NEW transaction.
    Returns True if that commit succeeded. Never raises, so the original
    error is not masked.
    """
    try:
        scan.status = "failed"
        scan.processed_at = None
        db.commit()
        return True
    except Exception:
        logger.exception(
            "[SCAN FAILED] Could not mark scan %s as failed; it stays "
            "'processing'. All files are kept.",
            scan_id,
        )
        try:
            db.rollback()
        except Exception:
            logger.exception("[SCAN FAILED] Rollback after mark-failed error also failed")
        return False


def _generated_file_in_use(db: Session, path: str, xray_path: str) -> bool:
    """
    True if anything still references this generated file, or if that
    cannot be checked (then the file is kept). The scan's own X-ray path
    always counts as in use: original X-rays are never deleted.
    """
    if path == xray_path:
        return True
    try:
        if db.query(Scan).filter(Scan.image_path == path).first() is not None:
            return True
        for column in (
            ScanComparison.highlighted_image_path,
            ScanComparison.difference_map_path,
        ):
            if db.query(ScanComparison).filter(column == path).first() is not None:
                return True
        return False
    except Exception:
        logger.exception("[SCAN FAILED] Could not check references to %s; keeping it", path)
        return True


def _handle_failed_scan(db: Session, scan: Scan, scan_id, xray_path: str, generated_paths) -> None:
    """
    Called when processing a saved "processing" scan fails before its final
    commit:
      1. roll back the incomplete results (detections, risk, SSIM, Model 2);
      2. mark the scan "failed" in a new transaction;
      3. only if step 2 worked, delete the generated SSIM images that nothing
         else references.
    The original X-ray is always kept (audit, debugging, reprocessing).
    Never raises.
    """
    try:
        db.rollback()
    except Exception:
        logger.exception("[SCAN FAILED] Rollback failed for scan %s", scan_id)

    if not _mark_scan_failed(db, scan, scan_id):
        return

    logger.warning(
        "[SCAN FAILED] Scan %s marked failed. Original X-ray kept at %s",
        scan_id,
        xray_path,
    )

    for path in dict.fromkeys(p for p in generated_paths if p):
        if _generated_file_in_use(db, path, xray_path):
            logger.info("[SCAN FAILED] Keeping %s (still referenced)", path)
            continue
        try:
            if delete_file(path):
                logger.info("[SCAN FAILED] Deleted generated file %s", path)
        except Exception:  # delete_file should not raise; never mask the real error
            logger.exception("[SCAN FAILED] Could not delete %s", path)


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

    try:
        db.commit()
    except Exception:
        # No scan row exists, so there is nothing to mark as failed. The
        # uploaded X-ray is kept (audit / reprocessing); log where it is.
        try:
            db.rollback()
        except Exception:
            logger.exception("[SCAN] Rollback after failed scan insert also failed")
        logger.exception(
            "[SCAN] Could not save the new scan. Uploaded X-ray kept at %s",
            storage_path,
        )
        raise HTTPException(status_code=500, detail=SCAN_SAVE_ERROR)

    db.refresh(scan)

    logger.info("[SCAN] Created scan: %s", scan.id)

    # Everything until the final commit succeeds is one unit: if any step
    # fails, the scan is marked "failed" instead of staying "processing".
    # Plain copies for the failure handler (see _mark_scan_failed).
    scan_id = scan.id
    xray_path = storage_path
    ssim_comparison = None

    try:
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
        logger.exception("[SCAN FAILED] Processing failed for scan %s", scan_id)
        generated = []
        if ssim_comparison is not None:
            generated = [
                ssim_comparison.highlighted_image_path,
                ssim_comparison.difference_map_path,
            ]
        _handle_failed_scan(db, scan, scan_id, xray_path, generated)
        raise HTTPException(status_code=500, detail=SCAN_SAVE_ERROR)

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