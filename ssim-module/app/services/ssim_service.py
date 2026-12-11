"""
Independent SSIM X-ray comparison service for CargoGuard backend integration.

Self-contained service module designed to be dropped into
`cargoguard-backend/app/services/ssim_service.py` without modifying shared
backend files until integration is approved.

Note: SSIM provides supporting structural-difference evidence only and must not
independently declare prohibited cargo or confirm tampering.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from skimage.metrics import structural_similarity as ssim


MIN_IMAGE_DIM = 7


@dataclass
class DifferenceRegion:
    """Bounding box and intensity stats for one changed region."""

    x: int
    y: int
    width: int
    height: int
    area: float
    mean_diff: float
    max_diff: int


def _load_image(image_path: str | Path) -> np.ndarray:
    """Validate path and decode an image with OpenCV."""
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Image path is not a file: {path}")

    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img is None or img.size == 0:
        raise ValueError(f"Could not decode valid image file: {path}")

    h, w = img.shape[:2]
    if h < MIN_IMAGE_DIM or w < MIN_IMAGE_DIM:
        raise ValueError(
            f"Image '{path.name}' ({w}x{h}) must be at least "
            f"{MIN_IMAGE_DIM}x{MIN_IMAGE_DIM} pixels."
        )
    return img


def _align_dimensions(
    image_a: np.ndarray, image_b: np.ndarray
) -> tuple[np.ndarray, np.ndarray, bool]:
    """Resize image_b to match image_a if their height/width differ."""
    h_a, w_a = image_a.shape[:2]
    h_b, w_b = image_b.shape[:2]
    if (h_a, w_a) == (h_b, w_b):
        return image_a, image_b, False

    interp = cv2.INTER_AREA if (w_a * h_a) < (w_b * h_b) else cv2.INTER_LINEAR
    resized_b = cv2.resize(image_b, (w_a, h_a), interpolation=interp)
    return image_a, resized_b, True


def _to_grayscale(image: np.ndarray) -> np.ndarray:
    """Normalize input image to 8-bit single-channel grayscale."""
    if image.ndim == 2:
        gray = image
    elif image.ndim == 3 and image.shape[2] == 1:
        gray = image[:, :, 0]
    elif image.ndim == 3 and image.shape[2] == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    elif image.ndim == 3 and image.shape[2] == 4:
        gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    else:
        raise ValueError(f"Unsupported channel shape: {image.shape}")

    if gray.dtype != np.uint8:
        gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return gray


def _to_bgr(image: np.ndarray) -> np.ndarray:
    """Convert grayscale or BGRA image to 3-channel BGR for overlays."""
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.ndim == 3 and image.shape[2] == 1:
        return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2BGR)
    if image.ndim == 3 and image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    return image.copy()


def _extract_regions(
    diff_u8: np.ndarray, diff_threshold: int, min_area: int
) -> list[DifferenceRegion]:
    """Identify significant changed regions from the 0-255 SSIM difference map."""
    _, binary = cv2.threshold(diff_u8, diff_threshold, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=2)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel, iterations=1)

    contours, _ = cv2.findContours(
        cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    regions: list[DifferenceRegion] = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        roi = diff_u8[y : y + h, x : x + w]
        regions.append(
            DifferenceRegion(
                x=int(x),
                y=int(y),
                width=int(w),
                height=int(h),
                area=round(area, 2),
                mean_diff=round(float(np.mean(roi)), 2),
                max_diff=int(np.max(roi)),
            )
        )

    regions.sort(key=lambda r: r.area, reverse=True)
    return regions


def _save_visualizations(
    gray_a: np.ndarray,
    gray_b: np.ndarray,
    aligned_b: np.ndarray,
    diff_u8: np.ndarray,
    score: float,
    regions: list[DifferenceRegion],
    output_dir: Path,
) -> tuple[str, str, str]:
    """Write difference heatmap, highlighted image, and comparison panel."""
    output_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}"

    diff_map_path = output_dir / f"ssim_{run_id}_diff_map.png"
    highlighted_path = output_dir / f"ssim_{run_id}_highlighted.png"
    panel_path = output_dir / f"ssim_{run_id}_panel.png"

    # 1. Colorized difference heatmap
    heatmap = cv2.applyColorMap(diff_u8, cv2.COLORMAP_INFERNO)
    cv2.imwrite(str(diff_map_path), heatmap)

    # 2. Highlighted Image B with bounding boxes
    annotated = _to_bgr(aligned_b)
    for idx, region in enumerate(regions, start=1):
        cv2.rectangle(
            annotated,
            (region.x, region.y),
            (region.x + region.width, region.y + region.height),
            (0, 0, 255),
            2,
        )
        cv2.putText(
            annotated,
            f"#{idx}",
            (region.x, max(region.y - 6, 15)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 0, 255),
            1,
            cv2.LINE_AA,
        )
    cv2.imwrite(str(highlighted_path), annotated)

    # 3. Side-by-side comparison panel
    fig, axes = plt.subplots(1, 4, figsize=(18, 4.8))
    axes[0].imshow(gray_a, cmap="gray")
    axes[0].set_title("Image A (Original)")
    axes[0].axis("off")

    axes[1].imshow(gray_b, cmap="gray")
    axes[1].set_title("Image B (Compared)")
    axes[1].axis("off")

    im_diff = axes[2].imshow(diff_u8, cmap="inferno", vmin=0, vmax=255)
    axes[2].set_title("SSIM Difference Map")
    axes[2].axis("off")
    fig.colorbar(im_diff, ax=axes[2], fraction=0.046, pad=0.04)

    axes[3].imshow(cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB))
    axes[3].set_title(f"Highlighted Changes ({len(regions)})")
    axes[3].axis("off")

    similarity_pct = max(0.0, min(100.0, score * 100.0))
    fig.suptitle(
        f"CargoGuard SSIM Comparison | SSIM: {score:.4f} ({similarity_pct:.2f}%)",
        fontsize=13,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(str(panel_path), dpi=150, bbox_inches="tight")
    plt.close(fig)

    return str(diff_map_path), str(highlighted_path), str(panel_path)


def compare_xray_images(
    image1_path: str | Path,
    image2_path: str | Path,
    output_dir: str | Path = "./outputs/service_diffs",
    diff_threshold: int = 50,
    min_area: int = 100,
) -> dict[str, Any]:
    """
    Compare two X-ray images using SSIM and return a structured result dict.

    Always returns a dictionary containing:
      - ssim_score (float | None)
      - similarity_percentage (float | None)
      - difference_map_path (str | None)
      - comparison_status ("success" | "failed")
      - error_message (str | None)
    """
    try:
        img_a = _load_image(image1_path)
        img_b = _load_image(image2_path)

        orig_dim_a = {"width": int(img_a.shape[1]), "height": int(img_a.shape[0])}
        orig_dim_b = {"width": int(img_b.shape[1]), "height": int(img_b.shape[0])}

        aligned_a, aligned_b, was_resized = _align_dimensions(img_a, img_b)
        gray_a = _to_grayscale(aligned_a)
        gray_b = _to_grayscale(aligned_b)

        score, ssim_map = ssim(gray_a, gray_b, full=True, data_range=255)
        min_local_ssim = round(float(np.min(ssim_map)), 6)
        diff_u8 = np.clip((1.0 - np.clip(ssim_map, 0.0, 1.0)) * 255.0, 0, 255).astype(
            np.uint8
        )
        regions = _extract_regions(diff_u8, diff_threshold=diff_threshold, min_area=min_area)

        total_pixels = float(gray_a.shape[0] * gray_a.shape[1])
        largest_region_area_ratio = (
            round(regions[0].area / total_pixels, 6) if regions and total_pixels > 0 else 0.0
        )

        diff_map_path, highlighted_path, panel_path = _save_visualizations(
            gray_a=gray_a,
            gray_b=gray_b,
            aligned_b=aligned_b,
            diff_u8=diff_u8,
            score=float(score),
            regions=regions,
            output_dir=Path(output_dir),
        )

        similarity_pct = round(max(0.0, min(100.0, float(score) * 100.0)), 2)
        return {
            "ssim_score": round(float(score), 6),
            "similarity_percentage": similarity_pct,
            "min_local_ssim": min_local_ssim,
            "largest_region_area_ratio": largest_region_area_ratio,
            "difference_map_path": diff_map_path,
            "highlighted_image_path": highlighted_path,
            "comparison_panel_path": panel_path,
            "comparison_status": "success",
            "error_message": None,
            "was_resized": was_resized,
            "original_dimensions": {"image1": orig_dim_a, "image2": orig_dim_b},
            "compared_dimensions": {
                "width": int(gray_a.shape[1]),
                "height": int(gray_a.shape[0]),
            },
            "changed_region_count": len(regions),
            "difference_regions": [asdict(r) for r in regions],
        }
    except Exception as exc:
        return {
            "ssim_score": None,
            "similarity_percentage": None,
            "min_local_ssim": None,
            "largest_region_area_ratio": None,
            "difference_map_path": None,
            "highlighted_image_path": None,
            "comparison_panel_path": None,
            "comparison_status": "failed",
            "error_message": str(exc),
        }
