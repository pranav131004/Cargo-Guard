"""
Generate synthetic cargo X-ray test image pairs for Phase 4 validation.

Creates realistic grayscale X-ray-style test images in `test_images/` covering:
1. Identical images
2. Slightly different images (minor sensor noise / subtle density change)
3. Added object
4. Removed object
5. Brightness and contrast differences
6. Different dimensions (960x720 vs 640x480)
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def create_base_cargo_xray(width: int = 640, height: int = 480) -> np.ndarray:
    """Create a synthetic 8-bit grayscale cargo X-ray scene."""
    rng = np.random.default_rng(42)

    # Light background represents open air in transmission X-ray scans.
    img = np.full((height, width), 232, dtype=np.float32)

    # Outer cargo container frame (dense metal frame = darker intensities).
    cv2.rectangle(img, (24, 24), (width - 24, height - 24), 95, 6)

    # Four cargo crates inside the container.
    crates = [
        (50, 50, 290, 220, 195),
        (330, 50, 590, 220, 188),
        (50, 255, 290, 430, 192),
        (330, 255, 590, 430, 185),
    ]
    for x1, y1, x2, y2, fill_val in crates:
        cv2.rectangle(img, (x1, y1), (x2, y2), fill_val, -1)
        cv2.rectangle(img, (x1, y1), (x2, y2), 145, 2)

    # Crate 1: electronic device silhouette (laptop-like rectangle + battery block).
    cv2.rectangle(img, (85, 90), (225, 185), 110, -1)
    cv2.rectangle(img, (100, 105), (155, 165), 65, -1)

    # Crate 2: cylindrical container/bottle + cap (target for removal test).
    cv2.rectangle(img, (410, 95), (495, 190), 80, -1)
    cv2.rectangle(img, (438, 78), (467, 95), 60, -1)

    # Crate 3: folded textiles (soft layered bands).
    for offset in range(0, 110, 22):
        cv2.rectangle(img, (75, 280 + offset), (260, 294 + offset), 165, -1)

    # Crate 4: dense mechanical gear/circle + rod.
    cv2.circle(img, (460, 340), 42, 70, -1)
    cv2.circle(img, (460, 340), 16, 150, -1)
    cv2.rectangle(img, (360, 325), (415, 355), 90, -1)

    # Subtle X-ray detector grain + slight Gaussian blur for realistic edges.
    img = cv2.GaussianBlur(img, (3, 3), 0.7)
    noise = rng.normal(0.0, 2.5, size=(height, width))
    img = np.clip(img + noise, 0, 255).astype(np.uint8)
    return img


def main() -> None:
    out_dir = Path(__file__).parent / "test_images"
    out_dir.mkdir(parents=True, exist_ok=True)

    base = create_base_cargo_xray()
    cv2.imwrite(str(out_dir / "base_cargo.png"), base)

    # Case 1: Identical copy
    cv2.imwrite(str(out_dir / "case1_identical.png"), base.copy())

    # Case 2: Slightly different (subtle sensor noise + tiny faint mark)
    rng = np.random.default_rng(99)
    slight = base.astype(np.float32) + rng.normal(0.0, 4.0, size=base.shape)
    slight = np.clip(slight, 0, 255).astype(np.uint8)
    cv2.circle(slight, (545, 140), 8, 150, -1)
    cv2.imwrite(str(out_dir / "case2_slightly_different.png"), slight)

    # Case 3: Added dense L-shaped metal object inside Crate 3
    added = base.copy()
    cv2.rectangle(added, (130, 305), (160, 395), 35, -1)
    cv2.rectangle(added, (130, 370), (220, 395), 35, -1)
    cv2.imwrite(str(out_dir / "case3_added_object.png"), added)

    # Case 4: Removed cylindrical object from Crate 2 (restore crate background)
    removed = base.copy()
    cv2.rectangle(removed, (405, 74), (502, 195), 188, -1)
    removed_blur = cv2.GaussianBlur(removed[72:198, 402:505], (3, 3), 0.7)
    removed[72:198, 402:505] = removed_blur
    cv2.imwrite(str(out_dir / "case4_removed_object.png"), removed)

    # Case 5: Brightness & contrast variation (simulating scanner exposure change)
    bright_contrast = cv2.convertScaleAbs(base, alpha=0.85, beta=22)
    cv2.imwrite(str(out_dir / "case5_brightness_contrast.png"), bright_contrast)

    # Case 6: Different dimensions (upscaled 960x720 version of base_cargo)
    resized_large = cv2.resize(base, (960, 720), interpolation=cv2.INTER_LINEAR)
    cv2.imwrite(str(out_dir / "case6_different_dimensions.png"), resized_large)

    # Case 7: Small synthetic knife-like addition (<1% area, mimics 96.8% global SSIM issue)
    small_knife = base.copy()
    cv2.rectangle(small_knife, (365, 290), (425, 304), 30, -1)
    cv2.rectangle(small_knife, (425, 292), (455, 302), 55, -1)
    cv2.imwrite(str(out_dir / "case7_small_knife_synthetic.png"), small_knife)

    # Case 8: Small 8x5 pixel translation shift (tests misalignment sensitivity)
    shift_m = np.float32([[1, 0, 8], [0, 1, 5]])
    shifted = cv2.warpAffine(
        base, shift_m, (base.shape[1], base.shape[0]), borderMode=cv2.BORDER_REPLICATE
    )
    cv2.imwrite(str(out_dir / "case8_shifted_8x5px.png"), shifted)

    print(f"Generated 9 synthetic X-ray test images in: {out_dir}")


if __name__ == "__main__":
    main()
