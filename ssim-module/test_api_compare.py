"""
Verification tests for Phase 6 (`POST /scans/compare-images`) using FastAPI TestClient.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def main() -> None:
    client = TestClient(app)
    test_dir = Path(__file__).parent / "test_images"

    # 1. Valid comparison: base_cargo vs case3_added_object
    with (
        open(test_dir / "base_cargo.png", "rb") as f1,
        open(test_dir / "case3_added_object.png", "rb") as f2,
    ):
        resp = client.post(
            "/scans/compare-images",
            files={
                "image1": ("base_cargo.png", f1, "image/png"),
                "image2": ("case3_added_object.png", f2, "image/png"),
            },
        )
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["comparison_status"] == "success"
    assert payload["changed_region_count"] == 1
    assert Path(payload["difference_map_path"]).exists()
    print(
        f"[PASS] POST /scans/compare-images (valid pair): "
        f"HTTP {resp.status_code}, ssim={payload['ssim_score']}, "
        f"regions={payload['changed_region_count']}, "
        f"diff_map={payload['difference_map_path']}"
    )

    # 2. Invalid file upload should return HTTP 400 cleanly
    with open(test_dir / "base_cargo.png", "rb") as f1:
        resp_bad = client.post(
            "/scans/compare-images",
            files={
                "image1": ("base_cargo.png", f1, "image/png"),
                "image2": ("bad.png", b"not-an-image", "image/png"),
            },
        )
    assert resp_bad.status_code == 400, resp_bad.text
    print(f"[PASS] POST /scans/compare-images (invalid upload): HTTP {resp_bad.status_code} -> {resp_bad.json()}")


if __name__ == "__main__":
    main()
