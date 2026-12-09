"""
Detection service: real YOLOv8 inference (Ultralytics).

The model is our YOLOv8m trained on OPIXray. It knows 5 classes, all of them
sharp objects that are prohibited in cargo:
    Folding_Knife, Multi-tool_Knife, Scissor, Straight_Knife, Utility_Knife

How it works:
- The weights file (.pt) is NOT in Git. Its path comes from the
  YOLO_MODEL_PATH setting in .env.
- The model is loaded once (on the first scan) and reused for every request.
- `run_detection(image_bytes)` takes the raw uploaded image bytes and returns
  a list of DetectionDict, the same shape the old mock returned, so the risk
  engine, DB models and API responses do not change.

Bounding boxes:
- YOLO gives boxes as pixel corners / centre-xywh. The DB and the frontend
  (XrayPreview.jsx) expect TOP-LEFT x/y plus width/height, normalised to 0-1.
  `_box_to_top_left_normalized()` does that conversion.

If the weights file is missing or cannot be loaded, a ModelNotAvailableError
is raised with a clear message. There is no mock fallback.
"""
import logging
import os
import threading
from typing import Any, Dict, List, Optional, TypedDict

import cv2
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)


class DetectionDict(TypedDict):
    item_label: str
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    is_prohibited: bool


class ModelNotAvailableError(RuntimeError):
    """Weights file missing, ultralytics not installed, or model failed to load."""


class InvalidImageError(ValueError):
    """The uploaded bytes are not a readable image."""


# The 5 OPIXray classes. All of them are prohibited items.
OPIXRAY_CLASSES = [
    "Folding_Knife",
    "Multi-tool_Knife",
    "Scissor",
    "Straight_Knife",
    "Utility_Knife",
]
PROHIBITED_LABELS = set(OPIXRAY_CLASSES)

# Accept small spelling differences in the model's class names
# (e.g. "folding knife", "Multi_tool_Knife", "scissors").
def _normalize_key(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


_LABEL_LOOKUP: Dict[str, str] = {_normalize_key(c): c for c in OPIXRAY_CLASSES}
_LABEL_LOOKUP[_normalize_key("Scissors")] = "Scissor"


def map_class_name(raw_name: str) -> str:
    """Map a model class name to our canonical OPIXray label (or keep it as is)."""
    return _LABEL_LOOKUP.get(_normalize_key(str(raw_name)), str(raw_name))


_model: Optional[Any] = None
_model_lock = threading.Lock()


def _load_model() -> Any:
    """Load the YOLO model once. Thread-safe."""
    global _model
    if _model is not None:
        return _model

    with _model_lock:
        if _model is not None:
            return _model

        path = (settings.yolo_model_path or "").strip().strip('"')
        if not path:
            raise ModelNotAvailableError(
                "YOLO_MODEL_PATH is not set. Add it to cargoguard-backend/.env, "
                "pointing to a copy of your trained .pt weights file."
            )
        if not os.path.isfile(path):
            raise ModelNotAvailableError(
                f"YOLO weights file not found at '{path}'. Check YOLO_MODEL_PATH in .env."
            )

        try:
            from ultralytics import YOLO  # imported here so the app can start without it
        except ImportError as exc:
            raise ModelNotAvailableError(
                "The 'ultralytics' package is not installed. Run: pip install -r requirements.txt"
            ) from exc

        try:
            model = YOLO(path)
        except Exception as exc:  # corrupt / incompatible checkpoint
            raise ModelNotAvailableError(f"Could not load YOLO weights from '{path}': {exc}") from exc

        names = getattr(model, "names", {}) or {}
        unknown = [n for n in (names.values() if isinstance(names, dict) else names)
                   if map_class_name(n) not in PROHIBITED_LABELS]
        if unknown:
            logger.warning("YOLO model has classes outside OPIXray: %s", unknown)
        logger.info("Loaded YOLO model from %s with classes %s", path, names)

        _model = model
        return _model


def reset_model_cache() -> None:
    """Forget the loaded model (used by tests, or after changing weights)."""
    global _model
    with _model_lock:
        _model = None


def decode_image(image_bytes: bytes) -> np.ndarray:
    """Turn uploaded bytes into a BGR image array (what Ultralytics expects)."""
    if not image_bytes:
        raise InvalidImageError("Uploaded image is empty")
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise InvalidImageError("Uploaded file is not a readable image (use JPG or PNG)")
    return img


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _box_to_top_left_normalized(
    x1: float, y1: float, x2: float, y2: float, img_w: int, img_h: int
) -> Dict[str, float]:
    """
    Convert pixel corner box (x1, y1, x2, y2) to top-left x/y + width/height,
    each normalised to 0-1 and clipped to the image.
    """
    nx1, ny1 = _clamp01(x1 / img_w), _clamp01(y1 / img_h)
    nx2, ny2 = _clamp01(x2 / img_w), _clamp01(y2 / img_h)
    return {
        "bbox_x": round(nx1, 4),
        "bbox_y": round(ny1, 4),
        "bbox_width": round(max(0.0, nx2 - nx1), 4),
        "bbox_height": round(max(0.0, ny2 - ny1), 4),
    }


def center_xywh_to_top_left(cx: float, cy: float, w: float, h: float) -> Dict[str, float]:
    """
    Convert a normalised centre-xywh box (YOLO's xywhn format) to top-left
    normalised format. Kept as a helper for anyone working with YOLO label files.
    """
    return _box_to_top_left_normalized(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, 1, 1)


def results_to_detections(result: Any, img_w: int, img_h: int) -> List[DetectionDict]:
    """Convert one Ultralytics Results object into our DetectionDict list."""
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return []

    names = getattr(result, "names", {}) or {}
    xyxy = boxes.xyxy.cpu().numpy() if hasattr(boxes.xyxy, "cpu") else np.asarray(boxes.xyxy)
    confs = boxes.conf.cpu().numpy() if hasattr(boxes.conf, "cpu") else np.asarray(boxes.conf)
    classes = boxes.cls.cpu().numpy() if hasattr(boxes.cls, "cpu") else np.asarray(boxes.cls)

    detections: List[DetectionDict] = []
    for (x1, y1, x2, y2), conf, cls_id in zip(xyxy, confs, classes):
        raw_name = names.get(int(cls_id), str(int(cls_id))) if isinstance(names, dict) else names[int(cls_id)]
        label = map_class_name(raw_name)
        box = _box_to_top_left_normalized(x1, y1, x2, y2, img_w, img_h)
        if box["bbox_width"] <= 0 or box["bbox_height"] <= 0:
            continue
        detections.append(
            DetectionDict(
                item_label=label,
                confidence=round(float(conf), 4),
                is_prohibited=label in PROHIBITED_LABELS,
                **box,
            )
        )

    detections.sort(key=lambda d: d["confidence"], reverse=True)
    return detections


def run_detection(image_bytes: bytes) -> List[DetectionDict]:
    """
    Run YOLOv8 on the uploaded image bytes.

    Raises:
        InvalidImageError: bytes are not a readable image.
        ModelNotAvailableError: weights missing / cannot be loaded.
    """
    img = decode_image(image_bytes)
    model = _load_model()
    img_h, img_w = img.shape[:2]

    predict_kwargs: Dict[str, Any] = {
        "conf": settings.yolo_conf_threshold,
        "iou": settings.yolo_iou_threshold,
        "imgsz": settings.yolo_img_size,
        "verbose": False,
    }
    if settings.yolo_device:
        predict_kwargs["device"] = settings.yolo_device

    results = model.predict(img, **predict_kwargs)
    if not results:
        return []
    return results_to_detections(results[0], img_w, img_h)
