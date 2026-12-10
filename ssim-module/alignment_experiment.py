"""
Task R4: Evaluate ORB and ECC image alignment before SSIM on shifted X-ray pairs.

Tests:
1. Shifted identical image (8x5 px shift) -> Unaligned vs ORB vs ECC
2. Shifted + small added knife (8x5 px shift + added blade) -> Unaligned vs ORB vs ECC
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

from src.ssim_comparator import extract_difference_regions, load_and_validate_image, to_grayscale


def align_orb_affine(ref_gray: np.ndarray, cur_gray: np.ndarray) -> tuple[np.ndarray, bool, str]:
    """Align cur_gray to ref_gray using ORB keypoints and partial affine RANSAC."""
    orb = cv2.ORB_create(nfeatures=1000)
    kp1, des1 = orb.detectAndCompute(ref_gray, None)
    kp2, des2 = orb.detectAndCompute(cur_gray, None)
    if des1 is None or des2 is None or len(kp1) < 6 or len(kp2) < 6:
        return cur_gray, False, "insufficient keypoints"

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = sorted(matcher.match(des2, des1), key=lambda m: m.distance)
    if len(matches) < 6:
        return cur_gray, False, "insufficient matches"

    good = matches[: max(12, len(matches) // 2)]
    pts_cur = np.float32([kp2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    pts_ref = np.float32([kp1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)

    matrix, inliers = cv2.estimateAffinePartial2D(pts_cur, pts_ref, method=cv2.RANSAC)
    if matrix is None:
        return cur_gray, False, "affine estimation failed"

    h, w = ref_gray.shape[:2]
    aligned = cv2.warpAffine(cur_gray, matrix, (w, h), borderMode=cv2.BORDER_REPLICATE)
    inlier_count = int(inliers.sum()) if inliers is not None else 0
    return aligned, True, f"ok (matches={len(good)}, inliers={inlier_count})"


def align_ecc(ref_gray: np.ndarray, cur_gray: np.ndarray) -> tuple[np.ndarray, bool, str]:
    """Align cur_gray to ref_gray using Enhanced Correlation Coefficient (ECC)."""
    warp_matrix = np.eye(2, 3, dtype=np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-5)
    try:
        cc, warp_matrix = cv2.findTransformECC(
            ref_gray.astype(np.float32),
            cur_gray.astype(np.float32),
            warp_matrix,
            cv2.MOTION_EUCLIDEAN,
            criteria,
        )
        h, w = ref_gray.shape[:2]
        aligned = cv2.warpAffine(
            cur_gray,
            warp_matrix,
            (w, h),
            flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )
        return aligned, True, f"ok (ecc={cc:.4f}, dx={warp_matrix[0, 2]:.2f}, dy={warp_matrix[1, 2]:.2f})"
    except cv2.error as exc:
        return cur_gray, False, f"ecc failed: {exc}"


def evaluate_pair(name: str, ref_gray: np.ndarray, cur_gray: np.ndarray) -> list[dict[str, Any]]:
    """Measure unaligned, ORB-aligned, and ECC-aligned SSIM metrics on one pair."""
    rows = []
    # Crop 12px border after alignment so border-replication edges don't skew comparison.
    margin = 12
    methods = [
        ("unaligned", lambda a, b: (b, True, "baseline")),
        ("orb_affine", align_orb_affine),
        ("ecc_euclidean", align_ecc),
    ]
    for method_name, fn in methods:
        t0 = time.perf_counter()
        aligned_b, ok, info = fn(ref_gray, cur_gray)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        a_crop = ref_gray[margin:-margin, margin:-margin]
        b_crop = aligned_b[margin:-margin, margin:-margin]
        score, ssim_map = ssim(a_crop, b_crop, full=True, data_range=255)
        diff_u8 = np.clip((1.0 - np.clip(ssim_map, 0.0, 1.0)) * 255.0, 0, 255).astype(np.uint8)
        _, regions = extract_difference_regions(diff_u8, diff_threshold=50, min_area=100)
        largest_area = regions[0].area if regions else 0.0
        rows.append(
            {
                "scenario": name,
                "method": method_name,
                "aligned_ok": ok,
                "info": info,
                "time_ms": elapsed_ms,
                "similarity_percentage": round(float(score) * 100.0, 2),
                "min_local_ssim": round(float(np.min(ssim_map)), 6),
                "changed_region_count": len(regions),
                "largest_region_area": largest_area,
            }
        )
    return rows


def main() -> None:
    root = Path(__file__).parent
    test_dir = root / "test_images"
    ref = to_grayscale(load_and_validate_image(test_dir / "base_cargo.png"))
    shifted = to_grayscale(load_and_validate_image(test_dir / "case8_shifted_8x5px.png"))

    # Also build shifted + small synthetic knife case
    knife = to_grayscale(load_and_validate_image(test_dir / "case7_small_knife_synthetic.png"))
    shift_m = np.float32([[1, 0, 8], [0, 1, 5]])
    shifted_knife = cv2.warpAffine(
        knife, shift_m, (knife.shape[1], knife.shape[0]), borderMode=cv2.BORDER_REPLICATE
    )

    all_rows = []
    all_rows.extend(evaluate_pair("shifted_only_8x5px", ref, shifted))
    all_rows.extend(evaluate_pair("shifted_8x5px_plus_knife", ref, shifted_knife))

    for r in all_rows:
        print(
            f"{r['scenario']:26s} | {r['method']:14s} | SSIM={r['similarity_percentage']:6.2f}% | "
            f"min_local={r['min_local_ssim']:7.4f} | regions={r['changed_region_count']:3d} | "
            f"{r['time_ms']:6.1f} ms | {r['info']}"
        )

    out_dir = root / "outputs" / "validation"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "alignment_experiment.json").write_text(
        json.dumps(all_rows, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
