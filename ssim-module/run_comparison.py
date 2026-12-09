"""
CLI runner for the CargoGuard SSIM-based X-ray image comparison module.

Example:
    python run_comparison.py --image1 test_images/scan_a.png --image2 test_images/scan_b.png
"""

from __future__ import annotations

import argparse
import sys

from src.ssim_comparator import compare_images


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare two cargo X-ray images using SSIM."
    )
    parser.add_argument("--image1", required=True, help="Path to original X-ray image.")
    parser.add_argument("--image2", required=True, help="Path to second X-ray image.")
    parser.add_argument(
        "--output-dir",
        default="outputs",
        help="Directory to save difference maps and JSON reports (default: outputs).",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Optional filename prefix for saved output artifacts.",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=50,
        help="Difference intensity threshold 0-255 for region detection (default: 50).",
    )
    parser.add_argument(
        "--min-area",
        type=int,
        default=100,
        help="Minimum contour area in pixels to report as a changed region (default: 100).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        result = compare_images(
            image1_path=args.image1,
            image2_path=args.image2,
            output_dir=args.output_dir,
            prefix=args.prefix,
            diff_threshold=args.threshold,
            min_area=args.min_area,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print("=== CargoGuard SSIM Comparison Result ===")
    print(f"SSIM Score:           {result['ssim_score']:.6f}")
    print(f"Similarity:           {result['similarity_percentage']:.2f}%")
    print(f"Resized Image 2:      {result['was_resized']}")
    print(f"Changed Regions:      {result['changed_region_count']}")
    for idx, region in enumerate(result["difference_regions"], start=1):
        print(
            f"  Region #{idx}: bbox=({region['x']}, {region['y']}, "
            f"{region['width']}x{region['height']}), area={region['area']}"
        )
    print("Saved Outputs:")
    for key, path in result["output_files"].items():
        print(f"  {key}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
