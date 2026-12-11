"""
Core SSIM-based X-ray image comparison module for CargoGuard.

Provides modular functions to:
1. Load and validate two cargo X-ray images with OpenCV.
2. Align dimensions when the two images have different resolutions.
3. Convert images to grayscale for structural analysis.
4. Compute the SSIM score and per-pixel SSIM difference map.
5. Detect and highlight significant structural difference regions.
6. Save difference maps, annotated images, comparison panels, and JSON results.

Note: SSIM provides supporting evidence of structural differences between two
scans; it does not independently classify cargo as prohibited or tampered.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import matplotlib

# Use non-interactive backend so image saving works in terminals and servers.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from skimage.metrics import structural_similarity as ssim


MIN_IMAGE_DIM = 7  # scikit-image SSIM requires at least 7x7 pixels for default window


@dataclass
class DifferenceRegion:
    """Bounding box and intensity metrics for one changed region."""

    x: int
    y: int
    width: int
    height: int
    area: float
    mean_diff: float
    max_diff: int


def load_and_validate_image(image_path: str | Path) -> np.ndarray:
    """Load an image from disk using OpenCV and verify that it is valid."""
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Path is not a file: {path}")

    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None or image.size == 0:
        raise ValueError(f"Unable to decode valid image from: {path}")

    height, width = image.shape[:2]
    if height < MIN_IMAGE_DIM or width < MIN_IMAGE_DIM:
        raise ValueError(
            f"Image '{path.name}' ({width}x{height}) is smaller than minimum "
            f"{MIN_IMAGE_DIM}x{MIN_IMAGE_DIM} required for SSIM."
        )
    return image


def align_dimensions(
    image_a: np.ndarray, image_b: np.ndarray
) -> tuple[np.ndarray, np.ndarray, bool]:
    """
    Ensure both images share the same (height, width) dimensions.

    If their dimensions differ, image_b is resized to match image_a using
    INTER_AREA (when downscaling) or INTER_LINEAR (when upscaling).
    """
    h_a, w_a = image_a.shape[:2]
    h_b, w_b = image_b.shape[:2]

    if (h_a, w_a) == (h_b, w_b):
        return image_a, image_b, False

    is_downscaling = (w_a * h_a) < (w_b * h_b)
    interpolation = cv2.INTER_AREA if is_downscaling else cv2.INTER_LINEAR
    resized_b = cv2.resize(image_b, (w_a, h_a), interpolation=interpolation)
    return image_a, resized_b, True


def to_grayscale(image: np.ndarray) -> np.ndarray:
    """Convert BGR, BGRA, or single-channel image to 8-bit grayscale."""
    if image.ndim == 2:
        gray = image
    elif image.ndim == 3 and image.shape[2] == 1:
        gray = image[:, :, 0]
    elif image.ndim == 3 and image.shape[2] == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    elif image.ndim == 3 and image.shape[2] == 4:
        gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    else:
        raise ValueError(f"Unsupported image channel shape: {image.shape}")

    if gray.dtype != np.uint8:
        # Normalize 16-bit or float X-rays cleanly into 0-255 uint8 range.
        gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return gray


def to_bgr(image: np.ndarray) -> np.ndarray:
    """Convert grayscale or BGRA image to 3-channel BGR for colored overlays."""
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.ndim == 3 and image.shape[2] == 1:
        return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2BGR)
    if image.ndim == 3 and image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    return image.copy()


def compute_ssim_and_diff_map(
    gray_a: np.ndarray, gray_b: np.ndarray
) -> tuple[float, float, np.ndarray]:
    """
    Compute the global SSIM score, minimum local SSIM, and a 0-255 difference map.

    In the returned uint8 difference map:
    - 0   means locally identical structure (SSIM = 1.0)
    - 255 means strong structural difference (SSIM <= 0.0)
    """
    score, ssim_map = ssim(gray_a, gray_b, full=True, data_range=255)
    min_local = float(np.min(ssim_map))
    # Clamp local SSIM to [0, 1] before inverting so 0 = identical, 255 = maximum diff.
    diff_float = 1.0 - np.clip(ssim_map, 0.0, 1.0)
    diff_u8 = np.clip(diff_float * 255.0, 0, 255).astype(np.uint8)
    return float(score), min_local, diff_u8


def extract_difference_regions(
    diff_u8: np.ndarray,
    diff_threshold: int = 50,
    min_area: int = 100,
) -> tuple[np.ndarray, list[DifferenceRegion]]:
    """
    Threshold the SSIM difference map and extract bounding boxes for
    significant changed regions.
    """
    _, binary_mask = cv2.threshold(diff_u8, diff_threshold, 255, cv2.THRESH_BINARY)

    # Morphological closing connects nearby fragments; opening removes tiny specks.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    cleaned_mask = cv2.morphologyEx(binary_mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    cleaned_mask = cv2.morphologyEx(cleaned_mask, cv2.MORPH_OPEN, kernel, iterations=1)

    contours, _ = cv2.findContours(
        cleaned_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    regions: list[DifferenceRegion] = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        roi_diff = diff_u8[y : y + h, x : x + w]
        regions.append(
            DifferenceRegion(
                x=int(x),
                y=int(y),
                width=int(w),
                height=int(h),
                area=round(area, 2),
                mean_diff=round(float(np.mean(roi_diff)), 2),
                max_diff=int(np.max(roi_diff)),
            )
        )

    regions.sort(key=lambda r: r.area, reverse=True)
    return cleaned_mask, regions


def draw_difference_boxes(
    image: np.ndarray, regions: list[DifferenceRegion]
) -> np.ndarray:
    """Draw numbered bounding boxes around detected difference regions."""
    annotated = to_bgr(image)
    for idx, region in enumerate(regions, start=1):
        top_left = (region.x, region.y)
        bottom_right = (region.x + region.width, region.y + region.height)
        cv2.rectangle(annotated, top_left, bottom_right, (0, 0, 255), 2)
        label = f"#{idx}"
        label_y = max(region.y - 6, 15)
        cv2.putText(
            annotated,
            label,
            (region.x, label_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 0, 255),
            1,
            cv2.LINE_AA,
        )
    return annotated


def save_outputs(
    gray_a: np.ndarray,
    gray_b: np.ndarray,
    diff_u8: np.ndarray,
    highlighted_b: np.ndarray,
    score: float,
    regions: list[DifferenceRegion],
    metadata: dict[str, Any],
    output_dir: str | Path,
    prefix: str,
) -> dict[str, str]:
    """Save difference map, highlighted image, 4-panel figure, and JSON report."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    diff_map_path = out_path / f"{prefix}_diff_map.png"
    highlighted_path = out_path / f"{prefix}_highlighted.png"
    panel_path = out_path / f"{prefix}_comparison_panel.png"
    json_path = out_path / f"{prefix}_result.json"

    # 1. Save colorized difference heatmap (INFERNO highlights structural changes clearly).
    diff_heatmap = cv2.applyColorMap(diff_u8, cv2.COLORMAP_INFERNO)
    cv2.imwrite(str(diff_map_path), diff_heatmap)

    # 2. Save Image B with red bounding boxes around significant changes.
    cv2.imwrite(str(highlighted_path), highlighted_b)

    # 3. Save 4-panel Matplotlib visual comparison.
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

    highlighted_rgb = cv2.cvtColor(highlighted_b, cv2.COLOR_BGR2RGB)
    axes[3].imshow(highlighted_rgb)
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

    # 4. Save structured JSON report.
    output_files = {
        "difference_map_path": str(diff_map_path),
        "highlighted_image_path": str(highlighted_path),
        "comparison_panel_path": str(panel_path),
        "json_report_path": str(json_path),
    }
    full_report = {**metadata, "output_files": output_files}
    json_path.write_text(json.dumps(full_report, indent=2), encoding="utf-8")

    return output_files


def compare_images(
    image1_path: str | Path,
    image2_path: str | Path,
    output_dir: str | Path = "outputs",
    prefix: str | None = None,
    diff_threshold: int = 50,
    min_area: int = 100,
) -> dict[str, Any]:
    """
    Run the end-to-end SSIM comparison pipeline on two X-ray images.

    Returns a structured dictionary with SSIM score, similarity percentage,
    detected difference regions, dimension details, and saved file paths.
    """
    img_a = load_and_validate_image(image1_path)
    img_b = load_and_validate_image(image2_path)

    orig_dim_a = {"width": int(img_a.shape[1]), "height": int(img_a.shape[0])}
    orig_dim_b = {"width": int(img_b.shape[1]), "height": int(img_b.shape[0])}

    aligned_a, aligned_b, was_resized = align_dimensions(img_a, img_b)
    gray_a = to_grayscale(aligned_a)
    gray_b = to_grayscale(aligned_b)

    score, min_local_ssim, diff_u8 = compute_ssim_and_diff_map(gray_a, gray_b)
    _, regions = extract_difference_regions(
        diff_u8, diff_threshold=diff_threshold, min_area=min_area
    )
    highlighted_b = draw_difference_boxes(aligned_b, regions)

    if prefix is None:
        stem_a = Path(image1_path).stem
        stem_b = Path(image2_path).stem
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        prefix = f"{stem_a}_vs_{stem_b}_{timestamp}"

    total_pixels = float(gray_a.shape[0] * gray_a.shape[1])
    largest_region_area_ratio = (
        round(regions[0].area / total_pixels, 6) if regions and total_pixels > 0 else 0.0
    )

    similarity_pct = round(max(0.0, min(100.0, score * 100.0)), 2)
    metadata: dict[str, Any] = {
        "image1_path": str(image1_path),
        "image2_path": str(image2_path),
        "original_dimensions": {"image1": orig_dim_a, "image2": orig_dim_b},
        "compared_dimensions": {
            "width": int(gray_a.shape[1]),
            "height": int(gray_a.shape[0]),
        },
        "was_resized": was_resized,
        "ssim_score": round(score, 6),
        "similarity_percentage": similarity_pct,
        "min_local_ssim": round(min_local_ssim, 6),
        "largest_region_area_ratio": largest_region_area_ratio,
        "diff_threshold": diff_threshold,
        "min_contour_area": min_area,
        "changed_region_count": len(regions),
        "difference_regions": [asdict(r) for r in regions],
        "comparison_status": "success",
    }

    output_files = save_outputs(
        gray_a=gray_a,
        gray_b=gray_b,
        diff_u8=diff_u8,
        highlighted_b=highlighted_b,
        score=score,
        regions=regions,
        metadata=metadata,
        output_dir=output_dir,
        prefix=prefix,
    )
    metadata["output_files"] = output_files
    return metadata
