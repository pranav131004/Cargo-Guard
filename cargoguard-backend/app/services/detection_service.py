"""
Detection service.

For now this returns realistic MOCK detections so the full upload -> analyze
-> risk -> dashboard pipeline works end-to-end while the YOLOv8 model is
being trained.

WHEN THE REAL MODEL IS READY:
Replace the body of `run_detection()` with actual YOLOv8 inference
(e.g. `from ultralytics import YOLO`, load model once at module import,
run `model(image_path)`, and map results into the same dict shape below).
Nothing else in the codebase needs to change, because every caller only
depends on this function's return shape, not its implementation.
"""
import random
from typing import List, TypedDict


class DetectionDict(TypedDict):
    item_label: str
    confidence: float
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    is_prohibited: bool


# Labels a trained model would realistically output for cargo X-ray screening
_PROHIBITED_LABELS = ["firearm", "ammunition", "narcotics_package", "explosive_material", "blade_weapon"]
_BENIGN_LABELS = ["electronics", "textiles", "machinery_parts", "packaged_food", "plastic_goods"]


def run_detection(image_path: str) -> List[DetectionDict]:
    """
    Mock detector: returns 0-3 random detections per image.
    Deterministic-ish randomness so demo results look plausible, not uniform.
    """
    num_detections = random.choices([0, 1, 2, 3], weights=[0.35, 0.35, 0.2, 0.1])[0]
    detections: List[DetectionDict] = []

    for _ in range(num_detections):
        is_prohibited = random.random() < 0.25  # ~25% chance a detection is a prohibited item
        label = random.choice(_PROHIBITED_LABELS) if is_prohibited else random.choice(_BENIGN_LABELS)

        detections.append(
            DetectionDict(
                item_label=label,
                confidence=round(random.uniform(0.55, 0.98), 2),
                bbox_x=round(random.uniform(0.05, 0.7), 3),
                bbox_y=round(random.uniform(0.05, 0.7), 3),
                bbox_width=round(random.uniform(0.1, 0.25), 3),
                bbox_height=round(random.uniform(0.1, 0.25), 3),
                is_prohibited=is_prohibited,
            )
        )

    return detections
