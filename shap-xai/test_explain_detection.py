"""
Offline pipeline verification for `shap-xai/explain_detection.py`.

Exercises the real `shap.Explainer` + `shap.maskers.Image` attribution flow and
heatmap export against a deterministic synthetic YOLO-like detector so the
module is verified even when real OPIXray `.pt` weights are not in the repo.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from explain_detection import explain_image


class _Boxes:
    def __init__(self, xyxy: np.ndarray, conf: np.ndarray, cls: np.ndarray) -> None:
        self.xyxy = xyxy
        self.conf = conf
        self.cls = cls

    def __len__(self) -> int:
        return len(self.xyxy)


class SyntheticBladeDetector:
    """Mimics `ultralytics.YOLO.predict` for a dark blade at (70, 80)-(140, 100)."""

    names = {0: "Folding_Knife"}

    def predict(self, img_bgr: np.ndarray, conf: float = 0.25, **kwargs):
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        # Target region where the dark blade sits in the synthetic image
        roi = gray[80:100, 70:140]
        # Darker pixels inside the blade box -> higher "knife confidence"
        darkness = float(np.clip((210.0 - float(np.mean(roi))) / 170.0, 0.0, 1.0))
        score = round(darkness, 4)
        if score < conf:
            boxes = _Boxes(
                xyxy=np.zeros((0, 4), dtype=np.float32),
                conf=np.zeros((0,), dtype=np.float32),
                cls=np.zeros((0,), dtype=np.float32),
            )
        else:
            boxes = _Boxes(
                xyxy=np.array([[68.0, 78.0, 142.0, 102.0]], dtype=np.float32),
                conf=np.array([score], dtype=np.float32),
                cls=np.array([0.0], dtype=np.float32),
            )
        return [SimpleNamespace(boxes=boxes, names=self.names)]


def main() -> None:
    examples_dir = Path(__file__).parent / "examples"
    examples_dir.mkdir(parents=True, exist_ok=True)
    out_path = examples_dir / "synthetic_blade_shap_demo.png"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        img_path = tmp_dir / "synthetic_xray.png"

        xray = np.full((180, 220, 3), 215, dtype=np.uint8)
        cv2.rectangle(xray, (70, 80), (140, 100), (30, 30, 30), -1)
        cv2.imwrite(str(img_path), xray)

        summary = explain_image(
            model=SyntheticBladeDetector(),
            image_path=img_path,
            output_path=out_path,
            target_class="Folding_Knife",
            masker_mode="blur(32,32)",
            max_evals=120,
            batch_size=16,
        )
        assert out_path.is_file() and out_path.stat().st_size > 0
        assert summary["target_class"] == "Folding_Knife"
        assert summary["target_confidence"] > 0.8
        assert summary["positive_attribution_sum"] > 0.0
        print("[PASS] SHAP offline pipeline verified:", summary)


if __name__ == "__main__":
    main()
