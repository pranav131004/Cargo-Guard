"""
Runs Ram's SSIM comparison (app/services/ssim_service.py) as part of a scan
upload and stores the result.

Reference image, in order of preference:
  1. An image uploaded together with the scan (`reference_image` form field)
  2. Depends on the scan's inspection_stage:
     - DESTINATION_INSPECTION: the shipment's FIRST baseline scan
       (BASELINE_INSPECTION). No baseline -> "skipped".
     - BASELINE_INSPECTION: nothing; the baseline is itself the reference
       -> "skipped".
     - no stage (old behaviour): the shipment's earliest earlier completed scan.
If no reference exists the comparison is "skipped".
Every lookup is filtered by the scan's own shipment_id.

SSIM is supporting evidence only. It does not change detections, the risk
score or the verdict, and a failure here never fails the upload.
"""
import logging
import tempfile
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Scan, ScanComparison
from app.schemas.schemas import ScanComparisonOut
from app.services.inspection_stages import (
    STAGE_BASELINE,
    STAGE_DESTINATION,
    find_baseline_scan,
)
from app.services.ssim_service import compare_xray_images
from app.services.storage_service import download_file, upload_file

logger = logging.getLogger(__name__)

SOURCE_UPLOADED = "uploaded"
SOURCE_PREVIOUS_SCAN = "previous_scan"
SOURCE_BASELINE_SCAN = "baseline_scan"


def find_reference_scan(db: Session, scan: Scan) -> Optional[Scan]:
    """Earliest completed scan of the same shipment, other than this one."""
    return (
        db.query(Scan)
        .filter(
            Scan.shipment_id == scan.shipment_id,
            Scan.id != scan.id,
            Scan.status == "completed",
        )
        .order_by(Scan.uploaded_at.asc())
        .first()
    )


def _compare_bytes(reference_bytes: bytes, current_bytes: bytes, out_dir: Path) -> dict:
    ref_path = out_dir / "reference.png"
    cur_path = out_dir / "current.png"
    ref_path.write_bytes(reference_bytes)
    cur_path.write_bytes(current_bytes)
    # image1 = reference, image2 = current: regions are drawn on the current scan
    return compare_xray_images(
        image1_path=ref_path,
        image2_path=cur_path,
        output_dir=out_dir / "outputs",
        diff_threshold=settings.ssim_diff_threshold,
        min_area=settings.ssim_min_area,
    )


def _store_image(local_path: Optional[str], name: str) -> Optional[str]:
    if not local_path:
        return None
    try:
        return upload_file(Path(local_path).read_bytes(), name, content_type="image/png")
    except Exception:  # images are optional extras
        logger.exception("Could not store SSIM image %s", name)
        return None


def to_out(row: ScanComparison) -> ScanComparisonOut:
    out = ScanComparisonOut.model_validate(row)
    out.message = row.error_message
    return out


def run_scan_comparison(
    db: Session,
    scan: Scan,
    current_bytes: bytes,
    reference_bytes: Optional[bytes] = None,
) -> Optional[ScanComparisonOut]:
    """
    Compares the new scan with its reference and adds a ScanComparison row to
    the session (the caller commits). Returns None when SSIM is switched off.
    """
    if not settings.ssim_enabled:
        return None

    reference_scan = None
    stage = getattr(scan, "inspection_stage", None)
    if reference_bytes:
        source = SOURCE_UPLOADED
    elif stage == STAGE_BASELINE:
        first = find_baseline_scan(db, scan.shipment_id, exclude_scan_id=scan.id)
        if first is None:
            message = (
                "Baseline scan saved. It is the reference for this shipment's "
                "destination scan, so there is nothing to compare it with yet."
            )
        else:
            message = (
                "Extra baseline scan saved. The shipment's first baseline scan "
                f"({first.id}) stays the reference for the destination scan."
            )
        return ScanComparisonOut(status="skipped", message=message)
    elif stage == STAGE_DESTINATION:
        reference_scan = find_baseline_scan(db, scan.shipment_id, exclude_scan_id=scan.id)
        if reference_scan is None or reference_scan.shipment_id != scan.shipment_id:
            return ScanComparisonOut(
                status="skipped",
                message=(
                    "No baseline scan for this shipment, so the destination scan "
                    "could not be compared. Upload a BASELINE_INSPECTION scan first."
                ),
            )
        source = SOURCE_BASELINE_SCAN
    else:
        reference_scan = find_reference_scan(db, scan)
        if reference_scan is None:
            return ScanComparisonOut(
                status="skipped",
                message="No earlier scan of this shipment to compare with",
            )
        source = SOURCE_PREVIOUS_SCAN

    row = ScanComparison(
        scan_id=scan.id,
        reference_scan_id=reference_scan.id if reference_scan else None,
        reference_source=source,
        status="failed",
        difference_regions=[],
    )

    try:
        if reference_scan is not None:
            reference_bytes = download_file(reference_scan.image_path)
        with tempfile.TemporaryDirectory() as tmp:
            result = _compare_bytes(reference_bytes, current_bytes, Path(tmp))
            if result.get("comparison_status") == "success":
                row.status = "success"
                row.ssim_score = result["ssim_score"]
                row.similarity_percentage = result["similarity_percentage"]
                row.changed_region_count = result["changed_region_count"]
                row.difference_regions = result["difference_regions"]
                row.was_resized = result["was_resized"]
                row.highlighted_image_path = _store_image(
                    result.get("highlighted_image_path"), f"ssim_{scan.id}_highlighted.png"
                )
                row.difference_map_path = _store_image(
                    result.get("difference_map_path"), f"ssim_{scan.id}_diff_map.png"
                )
            else:
                row.error_message = result.get("error_message") or "SSIM comparison failed"
    except Exception as exc:
        logger.exception("SSIM comparison failed for scan %s", scan.id)
        row.error_message = f"SSIM comparison failed: {exc}"

    db.add(row)
    return to_out(row)


def latest_comparison(db: Session, scan_id) -> Optional[ScanComparisonOut]:
    row = (
        db.query(ScanComparison)
        .filter(ScanComparison.scan_id == scan_id)
        .order_by(ScanComparison.created_at.desc())
        .first()
    )
    return to_out(row) if row else None
