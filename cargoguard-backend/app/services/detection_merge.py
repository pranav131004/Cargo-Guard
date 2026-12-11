"""
Turns model outputs into one list of DetectedItem.

Sources:
- YOLO: Model 1 (OPIXray, prohibited sharp objects).
- CARGO_MODEL: Model 2 (general cargo items), when CARGO_MODEL_PATH is set.
The functions for zero-shot items
(OWLv2 / CLIP) exist so the structure is ready, but nothing in the app
calls a zero-shot model yet; only tests build such items by hand.

Rules:
- Each model keeps its own score field and its own threshold.
  YOLO confidence and CLIP similarity are never compared.
- Items below their model's threshold are kept with above_threshold=False
  (shown for review, never used to claim a match or an undeclared item).
- Two boxes with the same category and IoU >= 0.5 are one object. The
  YOLO item is kept and the other is recorded in corroborated_by.
- Whole-image scene hints (no box) are never merged and never count as
  a detected object.
"""
from typing import Any, Dict, Iterable, List, Optional

from app.schemas.invoice import BBox, DetectedItem
from app.services.item_categories import canonical_category, cargo_class_category

YOLO_MODEL_NAME = "YOLOv8m OPIXray (5 classes)"

SOURCE_PRIORITY = {"YOLO": 0, "CARGO_MODEL": 1, "OPEN_VOCAB": 2, "CLIP_SCENE": 3}
SCORE_TYPE = {
    "YOLO": "detector_confidence",
    "CARGO_MODEL": "detector_confidence",
    "OPEN_VOCAB": "open_vocab_score",
    "CLIP_SCENE": "scene_similarity",
}
VALIDATION = {
    "YOLO": "validated_on_baggage",
    "CARGO_MODEL": "trained_detector",
    "OPEN_VOCAB": "experimental",
    "CLIP_SCENE": "scene_hint",
}
DEDUP_IOU = 0.5


def _get(obj: Any, key: str, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def yolo_to_items(detections: Iterable[Any], min_confidence: float) -> List[DetectedItem]:
    """YOLO detections (dicts from run_detection or Detection rows) -> DetectedItem."""
    items = []
    for d in detections:
        label = str(_get(d, "item_label"))
        conf = float(_get(d, "confidence") or 0.0)
        w, h = _get(d, "bbox_width"), _get(d, "bbox_height")
        bbox = None
        if w is not None and h is not None:
            bbox = BBox(
                x=float(_get(d, "bbox_x") or 0), y=float(_get(d, "bbox_y") or 0),
                width=float(w), height=float(h),
            )
        above = conf >= min_confidence
        items.append(DetectedItem(
            name=label,
            canonical_name=canonical_category(label),
            source="YOLO",
            model=YOLO_MODEL_NAME,
            score_type=SCORE_TYPE["YOLO"],
            confidence=round(conf, 4),
            bbox=bbox,
            is_prohibited=bool(_get(d, "is_prohibited", False)),
            validation_status=VALIDATION["YOLO"],
            above_threshold=above,
            notes=None if above else (
                f"YOLO confidence {conf:.2f} is below the invoice-matching "
                f"threshold {min_confidence:.2f}; shown for review only."
            ),
        ))
    return items


def cargo_to_items(detections: Iterable[Any], min_confidence: float, model_name: str) -> List[DetectedItem]:
    """Model 2 detections (dicts stored in cargo_model_runs) -> DetectedItem."""
    items = []
    for d in detections:
        label = str(_get(d, "item_label"))
        conf = float(_get(d, "confidence") or 0.0)
        w, h = _get(d, "bbox_width"), _get(d, "bbox_height")
        bbox = None
        if w is not None and h is not None:
            bbox = BBox(
                x=float(_get(d, "bbox_x") or 0), y=float(_get(d, "bbox_y") or 0),
                width=float(w), height=float(h),
            )
        above = conf >= min_confidence
        items.append(DetectedItem(
            name=label,
            canonical_name=_get(d, "canonical_name") or cargo_class_category(label),
            source="CARGO_MODEL",
            model=model_name,
            score_type=SCORE_TYPE["CARGO_MODEL"],
            confidence=round(conf, 4),
            bbox=bbox,
            is_prohibited=False,
            validation_status=VALIDATION["CARGO_MODEL"],
            above_threshold=above,
            notes=None if above else (
                f"Model 2 confidence {conf:.2f} is below the invoice-matching "
                f"threshold {min_confidence:.2f}; shown for review only."
            ),
        ))
    return items


def zero_shot_item(
    label: str,
    similarity: float,
    min_similarity: float,
    source: str = "OPEN_VOCAB",
    model: str = "not integrated (Phase 2)",
    bbox: Optional[Dict[str, float]] = None,
) -> DetectedItem:
    """
    Build an item from a future zero-shot model (OWLv2 box = OPEN_VOCAB,
    whole-image CLIP = CLIP_SCENE). Not called by the app in Phase 1.
    """
    if source not in ("OPEN_VOCAB", "CLIP_SCENE"):
        raise ValueError("zero-shot source must be OPEN_VOCAB or CLIP_SCENE")
    if source == "CLIP_SCENE":
        bbox = None  # whole-image score: no location
    above = similarity >= min_similarity
    return DetectedItem(
        name=label,
        canonical_name=canonical_category(label),
        source=source,
        model=model,
        score_type=SCORE_TYPE[source],
        similarity=round(float(similarity), 4),
        bbox=BBox(**bbox) if bbox else None,
        is_prohibited=False,
        validation_status=VALIDATION[source],
        above_threshold=above,
        notes="Experimental model, not validated on cargo X-ray images."
        + ("" if above else f" Score {similarity:.2f} is below its threshold {min_similarity:.2f}."),
    )


def iou(a: BBox, b: BBox) -> float:
    ax2, ay2 = a.x + a.width, a.y + a.height
    bx2, by2 = b.x + b.width, b.y + b.height
    iw = max(0.0, min(ax2, bx2) - max(a.x, b.x))
    ih = max(0.0, min(ay2, by2) - max(a.y, b.y))
    inter = iw * ih
    union = a.width * a.height + b.width * b.height - inter
    return inter / union if union > 0 else 0.0


def _score(item: DetectedItem) -> float:
    return item.confidence if item.confidence is not None else (item.similarity or 0.0)


def merge_detections(*sources: Iterable[DetectedItem]) -> List[DetectedItem]:
    """Combine lists from several models, removing double counts of one object."""
    all_items = [i for src in sources for i in src]
    # Higher-priority source first (YOLO), then higher score within a source.
    all_items.sort(key=lambda i: (SOURCE_PRIORITY.get(i.source, 9), -_score(i)))

    kept: List[DetectedItem] = []
    for item in all_items:
        duplicate_of = None
        if item.bbox is not None and item.canonical_name:
            for k in kept:
                if (
                    k.source != item.source
                    and k.bbox is not None
                    and k.canonical_name == item.canonical_name
                    and iou(k.bbox, item.bbox) >= DEDUP_IOU
                ):
                    duplicate_of = k
                    break
        if duplicate_of is None:
            kept.append(item.model_copy(deep=True))
        else:
            duplicate_of.corroborated_by.append({
                "source": item.source,
                "name": item.name,
                "score_type": item.score_type,
                "similarity": item.similarity,
                "confidence": item.confidence,
            })
    return kept
