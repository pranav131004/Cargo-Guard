"""
Task R1: Real OPIXray validation harness.

Place ~20 real OPIXray X-ray images inside `ssim-module/opixray_test_images/`
(gitignored) and run:
    python run_opixray_validation.py --input-dir opixray_test_images

For each image, builds 5 controlled test pairs (clearly labeling synthetic
tampering) and records:
  - Test case
  - SSIM percentage
  - Min local SSIM
  - Detected regions
  - Largest region area and area ratio
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.services.ssim_service import compare_xray_images

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def make_controlled_pairs(base_bgr: np.ndarray) -> list[tuple[str, np.ndarray, bool]]:
    """Return [(case_name, modified_image, is_synthetic_tamper), ...]."""
    h, w = base_bgr.shape[:2]
    pairs: list[tuple[str, np.ndarray, bool]] = []

    # 1. Identical image
    pairs.append(("identical", base_bgr.copy(), False))

    # 2. Small 5-10 pixel shift (dx=7, dy=5)
    shift_m = np.float32([[1, 0, 7], [0, 1, 5]])
    shifted = cv2.warpAffine(base_bgr, shift_m, (w, h), borderMode=cv2.BORDER_REPLICATE)
    pairs.append(("shift_7x5px", shifted, False))

    # 3. Brightness/exposure change
    bright = cv2.convertScaleAbs(base_bgr, alpha=0.90, beta=20)
    pairs.append(("brightness_change", bright, False))

    # 4. Synthetic tampering: added small knife-like dark crop
    added_knife = base_bgr.copy()
    kx1, ky1 = int(w * 0.55), int(h * 0.55)
    kx2, ky2 = min(w - 5, kx1 + max(28, int(w * 0.09))), min(h - 5, ky1 + max(10, int(h * 0.03)))
    cv2.rectangle(added_knife, (kx1, ky1), (kx2, ky2), (25, 25, 25), -1)
    pairs.append(("synthetic_added_knife_crop", added_knife, True))

    # 5. Synthetic tampering: removed object region (median/background patch fill)
    removed = base_bgr.copy()
    rx1, ry1 = int(w * 0.30), int(h * 0.30)
    rx2, ry2 = min(w - 5, rx1 + max(32, int(w * 0.12))), min(h - 5, ry1 + max(32, int(h * 0.12)))
    patch_color = tuple(int(c) for c in np.median(base_bgr, axis=(0, 1)))
    cv2.rectangle(removed, (rx1, ry1), (rx2, ry2), patch_color, -1)
    removed[ry1:ry2, rx1:rx2] = cv2.GaussianBlur(removed[ry1:ry2, rx1:rx2], (5, 5), 1.0)
    pairs.append(("synthetic_removed_object", removed, True))

    return pairs


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate SSIM on real OPIXray test images.")
    parser.add_argument(
        "--input-dir",
        default="opixray_test_images",
        help="Folder containing ~20 real OPIXray images (gitignored).",
    )
    parser.add_argument("--limit", type=int, default=20, help="Max images to process.")
    parser.add_argument("--diff-threshold", type=int, default=50)
    parser.add_argument("--min-area", type=int, default=100)
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    if not input_dir.exists():
        print(f"Input directory not found: {input_dir}")
        return 1

    images = sorted(
        p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    )[: args.limit]
    if not images:
        print(f"No X-ray images found in {input_dir}. Add OPIXray images first.")
        return 1

    records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for img_path in images:
            base = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
            if base is None:
                continue
            ref_path = tmp_dir / f"{img_path.stem}_ref.png"
            cv2.imwrite(str(ref_path), base)

            for case_name, mod_img, is_synthetic in make_controlled_pairs(base):
                mod_path = tmp_dir / f"{img_path.stem}_{case_name}.png"
                cv2.imwrite(str(mod_path), mod_img)
                res = compare_xray_images(
                    ref_path,
                    mod_path,
                    output_dir=tmp_dir / "vis",
                    diff_threshold=args.diff_threshold,
                    min_area=args.min_area,
                )
                largest_area = (
                    res["difference_regions"][0]["area"] if res.get("difference_regions") else 0.0
                )
                records.append(
                    {
                        "image": img_path.name,
                        "test_case": case_name,
                        "synthetic_tamper": is_synthetic,
                        "similarity_percentage": res["similarity_percentage"],
                        "min_local_ssim": res["min_local_ssim"],
                        "changed_region_count": res["changed_region_count"],
                        "largest_region_area": largest_area,
                        "largest_region_area_ratio": res["largest_region_area_ratio"],
                    }
                )

    out_dir = Path(__file__).parent / "outputs" / "validation"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "opixray_validation_results.json"
    out_json.write_text(json.dumps(records, indent=2), encoding="utf-8")

    # Print per-case aggregate summary
    print(f"Processed {len(images)} OPIXray images ({len(records)} comparisons):")
    print("| Test Case | Synthetic? | Mean SSIM % | Min Local SSIM (mean) | Mean Regions | Mean Largest Area |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: |")
    cases = list(dict.fromkeys(r["test_case"] for r in records))
    for case in cases:
        subset = [r for r in records if r["test_case"] == case]
        synth = "Yes" if subset[0]["synthetic_tamper"] else "No"
        mean_ssim = float(np.mean([r["similarity_percentage"] for r in subset]))
        mean_min_local = float(np.mean([r["min_local_ssim"] for r in subset]))
        mean_regions = float(np.mean([r["changed_region_count"] for r in subset]))
        mean_area = float(np.mean([r["largest_region_area"] for r in subset]))
        print(
            f"| {case} | {synth} | {mean_ssim:.2f}% | {mean_min_local:.4f} | "
            f"{mean_regions:.1f} | {mean_area:.1f} |"
        )
    print(f"\nSaved detailed results to {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
