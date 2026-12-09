"""
Proposed FastAPI router for `POST /scans/compare-images`.

Prototyped standalone inside `ssim-module/` so it can be tested without
modifying shared `cargoguard-backend` files.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.schemas import SSIMComparisonResponse
from app.services.ssim_service import compare_xray_images

router = APIRouter(prefix="/scans", tags=["scans"])

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
DIFF_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "outputs" / "api_diffs"


def _safe_suffix(filename: str | None) -> str:
    ext = Path(filename or "").suffix.lower()
    return ext if ext in ALLOWED_EXTENSIONS else ".png"


@router.post("/compare-images", response_model=SSIMComparisonResponse)
async def compare_images_endpoint(
    image1: UploadFile = File(..., description="Original X-ray scan image."),
    image2: UploadFile = File(..., description="Second X-ray scan image to compare."),
    diff_threshold: int = Form(50, ge=1, le=254),
    min_area: int = Form(100, ge=1),
) -> SSIMComparisonResponse:
    """
    Accept two uploaded X-ray images, run SSIM comparison via `ssim_service`,
    and return structured similarity metrics and difference map locations.
    """
    bytes_a = await image1.read()
    bytes_b = await image2.read()

    if not bytes_a or not bytes_b:
        raise HTTPException(status_code=400, detail="Both uploaded image files must be non-empty.")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        path_a = tmp_path / f"image1{_safe_suffix(image1.filename)}"
        path_b = tmp_path / f"image2{_safe_suffix(image2.filename)}"
        path_a.write_bytes(bytes_a)
        path_b.write_bytes(bytes_b)

        result = compare_xray_images(
            image1_path=path_a,
            image2_path=path_b,
            output_dir=DIFF_OUTPUT_DIR,
            diff_threshold=diff_threshold,
            min_area=min_area,
        )

    if result["comparison_status"] != "success":
        raise HTTPException(
            status_code=400,
            detail=result.get("error_message") or "SSIM comparison failed.",
        )

    return SSIMComparisonResponse(**result)
