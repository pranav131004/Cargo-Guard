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
        summary_rows.append(
            {
                "test_case": prefix,
                "ssim_score": result["ssim_score"],
                "similarity_percentage": result["similarity_percentage"],
                "was_resized": result["was_resized"],
                "original_dimensions": result["original_dimensions"],
                "changed_region_count": result["changed_region_count"],
                "difference_regions": result["difference_regions"],
                "comparison_panel_path": result["output_files"]["comparison_panel_path"],
            }
        )
        print(
            f"{prefix:28s} | SSIM={result['ssim_score']:.6f} "
            f"({result['similarity_percentage']:6.2f}%) | "
            f"resized={str(result['was_resized']):5s} | "
            f"regions={result['changed_region_count']}"
        )

    summary_path = out_dir / "validation_summary.json"
    summary_path.write_text(json.dumps(summary_rows, indent=2), encoding="utf-8")
    print(f"\nSaved validation summary to: {summary_path}")


if __name__ == "__main__":
    main()
