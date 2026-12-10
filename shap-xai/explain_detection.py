"""
Offline SHAP Explainable AI (XAI) for CargoGuard YOLOv8 Model 1 Detections.

Uses `shap.Explainer` with `shap.maskers.Image` (partition superpixel masking)
to explain why YOLOv8 assigns a specific confidence score to a selected
detection box (e.g., Folding_Knife, Scissor, or a false positive).

Note: This script is strictly offline (for research and model analysis) and is
kept separate from `cargoguard-backend/`.

Example usage (once you have OPIXray weights and images):
    python explain_detection.py `
      --weights path/to/opixray_best.pt `
      --image path/to/opixray_001.jpg `
      --output examples/opixray_001_knife_shap.png
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import shap


@dataclass
class SelectedDetection:
    """Target YOLO detection to explain with SHAP."""

    index: int
    class_id: int
    class_name: str
    confidence: float
    bbox_xyxy: tuple[float, float, float, float]


def compute_iou(box_a: tuple[float, float, float, float], box_b: tuple[float, float, float, float]) -> float:
    """Intersection-over-Union between two (x1, y1, x2, y2) boxes."""
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    denom = area_a + area_b - inter
    return inter / denom if denom > 0.0 else 0.0


def _extract_detections(result: Any) -> list[SelectedDetection]:
    """Convert one Ultralytics Results-like object into SelectedDetection rows."""
    boxes = getattr(result, "boxes", None)
    if boxes is None:
        return []

    names = getattr(result, "names", {}) or {}
    xyxy = boxes.xyxy.cpu().numpy() if hasattr(boxes.xyxy, "cpu") else np.asarray(boxes.xyxy)
    if len(xyxy) == 0:
        return []
    confs = boxes.conf.cpu().numpy() if hasattr(boxes.conf, "cpu") else np.asarray(boxes.conf)
    clss = boxes.cls.cpu().numpy() if hasattr(boxes.cls, "cpu") else np.asarray(boxes.cls)

    items: list[SelectedDetection] = []
    for idx, (coords, conf, cls_id) in enumerate(zip(xyxy, confs, clss)):
        cid = int(cls_id)
        cname = names.get(cid, str(cid)) if isinstance(names, dict) else str(names[cid])
        items.append(
            SelectedDetection(
                index=idx,
                class_id=cid,
                class_name=str(cname),
                confidence=float(conf),
                bbox_xyxy=tuple(float(v) for v in coords),
            )
        )
    items.sort(key=lambda d: d.confidence, reverse=True)
    return items


def select_target_detection(
    detections: list[SelectedDetection],
    target_class: str | None = None,
    det_index: int = 0,
) -> SelectedDetection:
    """Select the detection box whose confidence SHAP will explain."""
    if not detections:
        raise ValueError("No YOLO detections found above the initial confidence threshold.")

    candidates = detections
    if target_class:
        wanted = target_class.strip().lower()
        candidates = [d for d in detections if d.class_name.lower() == wanted]
        if not candidates:
            available = ", ".join(sorted({d.class_name for d in detections}))
            raise ValueError(
                f"No detections matched target class '{target_class}'. Available: {available}"
            )

    if det_index < 0 or det_index >= len(candidates):
        raise IndexError(
            f"det_index={det_index} out of range for {len(candidates)} candidate detection(s)."
        )
    return candidates[det_index]


def build_yolo_confidence_predictor(
    model: Any,
    target: SelectedDetection,
    imgsz: int = 640,
    iou_match: float = 0.25,
    eval_conf: float = 0.01,
):
    """
    Create a batch prediction function for `shap.Explainer`.

    Given a batch of masked RGB images `(B, H, W, 3)`, runs YOLO inference with
    a low confidence floor (`eval_conf`) and returns shape `(B, 1)` containing
    the maximum confidence for `target.class_id` overlapping `target.bbox_xyxy`.
    """

    def predict_batch(images_rgb: np.ndarray) -> np.ndarray:
        batch = np.asarray(images_rgb)
        if batch.ndim == 3:
            batch = batch[None, ...]

        scores = np.zeros((len(batch), 1), dtype=np.float32)
        for i, rgb in enumerate(batch):
            bgr = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2BGR)
            results = model.predict(
                bgr,
                conf=eval_conf,
                iou=0.45,
                imgsz=imgsz,
                verbose=False,
            )
            if not results:
                continue

            best_conf = 0.0
            for det in _extract_detections(results[0]):
                if det.class_id != target.class_id:
                    continue
                if compute_iou(det.bbox_xyxy, target.bbox_xyxy) >= iou_match:
                    best_conf = max(best_conf, det.confidence)
            scores[i, 0] = best_conf
        return scores

    return predict_batch


def save_shap_heatmap(
    img_rgb: np.ndarray,
    shap_grid: np.ndarray,
    target: SelectedDetection,
    base_value: float,
    output_path: Path,
) -> None:
    """
    Save a 3-panel visualization showing:
      1. Original X-ray with the target YOLO detection box
      2. Raw signed SHAP heatmap (red = increases confidence, blue = decreases)
      3. Overlay of absolute/signed SHAP attribution onto the X-ray image
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Sum across RGB channels to get a 2D spatial attribution map (H, W)
    spatial_attr = np.sum(shap_grid, axis=-1) if shap_grid.ndim == 3 else shap_grid
    max_abs = float(np.max(np.abs(spatial_attr))) or 1e-6

    annotated = img_rgb.copy()
    x1, y1, x2, y2 = (int(round(v)) for v in target.bbox_xyxy)
    cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 220, 0), 2)
    cv2.putText(
        annotated,
        f"{target.class_name} ({target.confidence:.2f})",
        (x1, max(y1 - 8, 16)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 220, 0),
        2,
        cv2.LINE_AA,
    )

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2))

    axes[0].imshow(annotated)
    axes[0].set_title("Target YOLO Detection")
    axes[0].axis("off")

    hm = axes[1].imshow(spatial_attr, cmap="RdBu_r", vmin=-max_abs, vmax=max_abs)
    axes[1].set_title("SHAP Attribution (Red=+Conf, Blue=-Conf)")
    axes[1].axis("off")
    fig.colorbar(hm, ax=axes[1], fraction=0.046, pad=0.04)

    axes[2].imshow(annotated)
    axes[2].imshow(spatial_attr, cmap="RdBu_r", alpha=0.55, vmin=-max_abs, vmax=max_abs)
    axes[2].set_title("X-Ray + SHAP Overlay")
    axes[2].axis("off")

    fig.suptitle(
        f"YOLO SHAP Explanation | Class: {target.class_name} | "
        f"Conf: {target.confidence:.3f} (Baseline: {base_value:.3f})",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(str(output_path), dpi=150, bbox_inches="tight")
    plt.close(fig)


def explain_image(
    model: Any,
    image_path: str | Path,
    output_path: str | Path,
    target_class: str | None = None,
    det_index: int = 0,
    init_conf: float = 0.25,
    imgsz: int = 640,
    masker_mode: str = "inpaint_telea",
    max_evals: int = 250,
    batch_size: int = 32,
) -> dict[str, Any]:
    """Run YOLO detection, compute SHAP superpixel attributions, and save heatmap."""
    img_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img_bgr is None or img_bgr.size == 0:
        raise ValueError(f"Could not read valid image from: {image_path}")
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

    init_results = model.predict(img_bgr, conf=init_conf, iou=0.45, imgsz=imgsz, verbose=False)
    detections = _extract_detections(init_results[0]) if init_results else []
    target = select_target_detection(detections, target_class=target_class, det_index=det_index)

    predict_fn = build_yolo_confidence_predictor(model, target=target, imgsz=imgsz)
    masker = shap.maskers.Image(masker_mode, img_rgb.shape)
    explainer = shap.Explainer(predict_fn, masker, output_names=[target.class_name])
    shap_values = explainer(img_rgb[None, ...], max_evals=max_evals, batch_size=batch_size)

    shap_grid = np.asarray(shap_values.values[0, ..., 0])
    base_val = float(np.asarray(shap_values.base_values).ravel()[0])

    out_path = Path(output_path)
    save_shap_heatmap(
        img_rgb=img_rgb,
        shap_grid=shap_grid,
        target=target,
        base_value=base_val,
        output_path=out_path,
    )

    return {
        "image_path": str(image_path),
        "output_path": str(out_path),
        "target_class": target.class_name,
        "target_confidence": round(target.confidence, 4),
        "baseline_confidence": round(base_val, 4),
        "bbox_xyxy": [round(v, 2) for v in target.bbox_xyxy],
        "max_evals": max_evals,
        "masker_mode": masker_mode,
        "positive_attribution_sum": round(float(np.sum(np.maximum(shap_grid, 0.0))), 4),
        "negative_attribution_sum": round(float(np.sum(np.minimum(shap_grid, 0.0))), 4),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Explain YOLOv8 OPIXray detections using SHAP image masking."
    )
    parser.add_argument("--weights", required=True, help="Path to trained YOLO .pt weights.")
    parser.add_argument("--image", required=True, help="Path to cargo X-ray image.")
    parser.add_argument(
        "--output",
        default="examples/shap_heatmap.png",
        help="Path to save the generated SHAP heatmap PNG.",
    )
    parser.add_argument("--target-class", default=None, help="Optional class name filter.")
    parser.add_argument("--det-index", type=int, default=0, help="Detection index to explain.")
    parser.add_argument("--init-conf", type=float, default=0.25, help="Initial YOLO conf threshold.")
    parser.add_argument("--imgsz", type=int, default=640, help="YOLO inference size.")
    parser.add_argument(
        "--masker",
        default="inpaint_telea",
        help="SHAP image masker mode (e.g. 'inpaint_telea', 'blur(32,32)').",
    )
    parser.add_argument("--max-evals", type=int, default=250, help="SHAP evaluation budget.")
    parser.add_argument("--batch-size", type=int, default=32, help="SHAP batch size.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    from ultralytics import YOLO

    weights_path = Path(args.weights)
    if not weights_path.is_file():
        raise FileNotFoundError(f"YOLO weights file not found: {weights_path}")

    model = YOLO(str(weights_path))
    summary = explain_image(
        model=model,
        image_path=args.image,
        output_path=args.output,
        target_class=args.target_class,
        det_index=args.det_index,
        init_conf=args.init_conf,
        imgsz=args.imgsz,
        masker_mode=args.masker,
        max_evals=args.max_evals,
        batch_size=args.batch_size,
    )
    print("=== CargoGuard YOLO SHAP Explanation ===")
    for k, v in summary.items():
        print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
