"""
Run all 6 Phase 4 validation scenarios and record actual SSIM results.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.ssim_comparator import compare_images


TEST_CASES = [
    ("case1_identical", "base_cargo.png", "case1_identical.png"),
    ("case2_slightly_different", "base_cargo.png", "case2_slightly_different.png"),
    ("case3_added_object", "base_cargo.png", "case3_added_object.png"),
    ("case4_removed_object", "base_cargo.png", "case4_removed_object.png"),
    ("case5_brightness_contrast", "base_cargo.png", "case5_brightness_contrast.png"),
    ("case6_different_dimensions", "base_cargo.png", "case6_different_dimensions.png"),
    ("case7_small_knife_synthetic", "base_cargo.png", "case7_small_knife_synthetic.png"),
    ("case8_shifted_8x5px", "base_cargo.png", "case8_shifted_8x5px.png"),
]


def main() -> None:
    root = Path(__file__).parent
    test_dir = root / "test_images"
    out_dir = root / "outputs" / "validation"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    for prefix, img1_name, img2_name in TEST_CASES:
        result = compare_images(
            image1_path=test_dir / img1_name,
            image2_path=test_dir / img2_name,
            output_dir=out_dir,
            prefix=prefix,
        )
        largest_area = (
            result["difference_regions"][0]["area"] if result["difference_regions"] else 0.0
        )
        summary_rows.append(
            {
                "test_case": prefix,
                "ssim_score": result["ssim_score"],
                "similarity_percentage": result["similarity_percentage"],
                "min_local_ssim": result["min_local_ssim"],
                "largest_region_area": largest_area,
                "largest_region_area_ratio": result["largest_region_area_ratio"],
                "was_resized": result["was_resized"],
                "original_dimensions": result["original_dimensions"],
                "changed_region_count": result["changed_region_count"],
                "difference_regions": result["difference_regions"],
                "comparison_panel_path": result["output_files"]["comparison_panel_path"],
            }
        )
        print(
            f"{prefix:28s} | SSIM={result['similarity_percentage']:6.2f}% | "
            f"min_local={result['min_local_ssim']:7.4f} | "
            f"regions={result['changed_region_count']:3d} | "
            f"largest_area={largest_area:7.1f} ({result['largest_region_area_ratio']:.5f})"
        )

    summary_path = out_dir / "validation_summary.json"
    summary_path.write_text(json.dumps(summary_rows, indent=2), encoding="utf-8")
    print(f"\nSaved validation summary to: {summary_path}")


if __name__ == "__main__":
    main()
