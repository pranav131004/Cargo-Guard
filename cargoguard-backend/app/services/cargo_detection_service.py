"""
Model 2: general cargo item detection (runs ALONGSIDE the YOLO model).

Model 1 (detection_service.py, OPIXray) screens for prohibited sharp
objects and drives the risk score and verdict. Model 2 looks for ordinary
cargo goods (phones, laptops, tablets, power banks, liquids, lighters...)
so invoice lines can be checked against the X-ray. Its results:
- are stored separately (table cargo_model_runs), never in `detections`;
- never change the risk score, the verdict or prohibited-item screening;
- are only used by the invoice comparison.

Settings (.env):
    CARGO_MODEL_PATH   full path to the Model 2 .pt file (empty = off)
    CARGO_MODEL_NAME   name shown to officers
    CARGO_MODEL_CONF_THRESHOLD  detector threshold (default 0.25)

Model 2 is YOLOv8 fine-tuned on an LDXray subset (6 classes: Mobile_Phone,
Powerbank, Laptop, Tablet, Liquid_Container, Nonmetallic_Lighter). To use
other weights, change CARGO_MODEL_PATH and CARGO_MODEL_NAME and restart; no
code change is needed, because the categories the model can see are read
from the weights' own class names.

A Model 2 problem (missing file, load error, crash) never fails a scan
upload: the run is returned with status "failed" and an error message, and
the invoice comparison falls back to Model 1 only.
"""
import logging
import os
import threading
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.services.detection_service import decode_image, results_to_detections
from app.services.item_categories import cargo_class_category

logger = logging.getLogger(__name__)

STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"

DEFAULT_MODEL_NAME = "Model 2 (cargo items)"


class CargoModelError(RuntimeError):
    """Model 2 weights missing or cannot be loaded."""


_model: Optional[Any] = None
_model_path: Optional[str] = None
_model_lock = threading.Lock()


def configured_path() -> str:
    return (settings.cargo_model_path or "").strip().strip('"')


def is_enabled() -> bool:
    """Model 2 is on when CARGO_MODEL_PATH is set."""
    return bool(configured_path())


def model_display_name() -> str:
    return (settings.cargo_model_name or "").strip() or DEFAULT_MODEL_NAME


def _class_names(model: Any) -> List[str]:
    names = getattr(model, "names", {}) or {}
    if isinstance(names, dict):
        return [str(names[k]) for k in sorted(names)]
    return [str(n) for n in names]


def categories_for(class_names: List[str]) -> List[str]:
    """Canonical categories a model with these class names can see."""
    return sorted({c for c in (cargo_class_category(n) for n in class_names) if c})


def _load_model() -> Any:
    """Load Model 2 once (reloads if CARGO_MODEL_PATH changed). Thread-safe."""
    global _model, _model_path
    path = configured_path()
    if _model is not None and _model_path == path:
        return _model

    with _model_lock:
        if _model is not None and _model_path == path:
            return _model
        if not path:
            raise CargoModelError("CARGO_MODEL_PATH is not set.")
        if not os.path.isfile(path):
            raise CargoModelError(f"Model 2 weights file not found at '{path}'. Check CARGO_MODEL_PATH in .env.")
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise CargoModelError("The 'ultralytics' package is not installed.") from exc
        try:
            model = YOLO(path)
        except Exception as exc:  # corrupt / incompatible checkpoint
            raise CargoModelError(f"Could not load Model 2 weights from '{path}': {exc}") from exc

        names = _class_names(model)
        unknown = [n for n in names if cargo_class_category(n) is None]
        if unknown:
            logger.warning("Model 2 classes with no invoice category (ignored for matching): %s", unknown)
        logger.info("Loaded Model 2 from %s with classes %s", path, names)
        _model, _model_path = model, path
        return _model


def reset_model_cache() -> None:
    global _model, _model_path
    with _model_lock:
        _model, _model_path = None, None


def _detections(result: Any, img_w: int, img_h: int) -> List[Dict[str, Any]]:
    out = []
    for d in results_to_detections(result, img_w, img_h):
        d = dict(d)
        d["is_prohibited"] = False  # Model 2 never screens for prohibited items
        d["canonical_name"] = cargo_class_category(d["item_label"])
        out.append(d)
    return out


def run_cargo_detection(image_bytes: bytes) -> Optional[Dict[str, Any]]:
    """
    Run Model 2 on the image. Returns None when Model 2 is switched off.
    Never raises: problems come back as status "failed" with an error.

    Returned dict (also what is stored in cargo_model_runs):
        status, model_name, class_names, categories, detections, error
    """
    if not is_enabled():
        return None

    run: Dict[str, Any] = {
        "status": STATUS_FAILED,
        "model_name": model_display_name(),
        "class_names": [],
        "categories": [],
        "detections": [],
        "error": None,
    }
    try:
        img = decode_image(image_bytes)
        model = _load_model()
        names = _class_names(model)
        run["class_names"] = names
        run["categories"] = categories_for(names)

        kwargs: Dict[str, Any] = {
            "conf": settings.cargo_model_conf_threshold,
            "iou": settings.yolo_iou_threshold,
            "imgsz": settings.yolo_img_size,
            "verbose": False,
        }
        if settings.yolo_device:
            kwargs["device"] = settings.yolo_device
        results = model.predict(img, **kwargs)
        img_h, img_w = img.shape[:2]
        run["detections"] = _detections(results[0], img_w, img_h) if results else []
        run["status"] = STATUS_COMPLETED
    except Exception as exc:  # noqa: BLE001 - Model 2 must never break the upload
        logger.warning("Model 2 failed: %s", exc)
        run["error"] = str(exc)
    return run
