"""Phase 2 environment verification script for the CargoGuard SSIM module."""

import sys
import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import skimage
from skimage.metrics import structural_similarity as ssim


def main() -> None:
    print(f"Python:       {sys.version.split()[0]}")
    print(f"OpenCV:       {cv2.__version__}")
    print(f"NumPy:        {np.__version__}")
    print(f"scikit-image: {skimage.__version__}")
    print(f"Matplotlib:   {matplotlib.__version__}")

    # Sanity check: SSIM on two identical synthetic grayscale arrays should be 1.0
    sample = np.zeros((64, 64), dtype=np.uint8)
    cv2.rectangle(sample, (16, 16), (48, 48), 200, -1)
    score, diff_map = ssim(sample, sample, full=True, data_range=255)
    assert abs(score - 1.0) < 1e-9, f"Expected 1.0, got {score}"
    assert diff_map.shape == sample.shape
    plt.close("all")

    print(f"Sanity check passed: identical-image SSIM = {score:.4f}")


if __name__ == "__main__":
    main()
