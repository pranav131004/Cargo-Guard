"""
Standalone verification script for Phase 5 (`app/services/ssim_service.py`).
Tests success cases (added object, different dimensions) and error handling
(missing file, invalid image file).
"""

from __future__ import annotations

import json
from pathlib import Path

from app.services.ssim_service import compare_xray_images


def main() -> None:
    root = Path(__file__).parent
    test_dir = root / "test_images"
    out_dir = root / "outputs" / "service_tests"

    # 1. Added object test
    res_added = compare_xray_images(
        test_dir / "base_cargo.png",
        test_dir / "case3_added_object.png",
        output_dir=out_dir,
    )
    assert res_added["comparison_status"] == "success"
    assert res_added["error_message"] is None
    assert Path(res_added["difference_map_path"]).exists()
    print("[PASS] Added object:", json.dumps(res_added, indent=2))

    # 2. Different dimensions test
    res_resized = compare_xray_images(
        test_dir / "base_cargo.png",
        test_dir / "case6_different_dimensions.png",
        output_dir=out_dir,
    )
    assert res_resized["comparison_status"] == "success"
    assert res_resized["was_resized"] is True
    print(
        f"[PASS] Different dimensions: status={res_resized['comparison_status']}, "
        f"ssim={res_resized['ssim_score']}, resized={res_resized['was_resized']}"
    )

    # 3. Missing file error handling
    res_missing = compare_xray_images(
        test_dir / "base_cargo.png",
        test_dir / "does_not_exist.png",
        output_dir=out_dir,
    )
    assert res_missing["comparison_status"] == "failed"
    assert res_missing["ssim_score"] is None
    assert res_missing["error_message"] is not None
    print(f"[PASS] Missing file handled: {res_missing['error_message']}")

    # 4. Invalid image file error handling
    invalid_file = out_dir / "not_an_image.txt"
    out_dir.mkdir(parents=True, exist_ok=True)
    invalid_file.write_text("not image bytes", encoding="utf-8")
    res_invalid = compare_xray_images(
        test_dir / "base_cargo.png",
        invalid_file,
        output_dir=out_dir,
    )
    assert res_invalid["comparison_status"] == "failed"
    assert res_invalid["error_message"] is not None
    print(f"[PASS] Invalid file handled: {res_invalid['error_message']}")


if __name__ == "__main__":
    main()
