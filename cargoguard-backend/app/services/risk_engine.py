"""
Risk engine.

Combines AI detection results with declared shipment info to produce a
risk level, numeric score, and human-readable reasons/inconsistencies.

This logic is intentionally simple and rule-based right now (explainable,
easy to tune). It can later be swapped for a weighted model or ML
classifier without changing its input/output shape.
"""
from typing import List, Tuple

from app.services.detection_service import DetectionDict


def assess_risk(
    detections: List[DetectionDict],
    declared_category: str | None,
    declared_weight_kg: float | None,
) -> Tuple[str, float, List[str], List[str]]:
    """
    Returns: (risk_level, risk_score, reasons, inconsistencies)
    """
    score = 0.0
    reasons: List[str] = []
    inconsistencies: List[str] = []

    prohibited = [d for d in detections if d["is_prohibited"]]
    benign = [d for d in detections if not d["is_prohibited"]]

    # --- Rule 1: prohibited items are the biggest risk driver ---
    if prohibited:
        score += 40 * len(prohibited)
        for d in prohibited:
            reasons.append(
                f"Detected prohibited item '{d['item_label']}' with {int(d['confidence'] * 100)}% confidence"
            )

    # --- Rule 2: high-confidence detections in general raise score slightly ---
    high_conf = [d for d in detections if d["confidence"] >= 0.85]
    if high_conf:
        score += 5 * len(high_conf)

    # --- Rule 3: cross-check detected item categories vs declared category ---
    if declared_category and benign:
        declared_lower = declared_category.lower()
        mismatched = [d for d in benign if declared_lower not in d["item_label"].lower()]
        if mismatched and len(mismatched) == len(benign):
            score += 15
            inconsistencies.append(
                f"Declared cargo category is '{declared_category}' but scan shows items "
                f"like '{mismatched[0]['item_label']}', which doesn't match the declaration"
            )

    # --- Rule 4: no declared weight at all is a minor red flag ---
    if declared_weight_kg is None:
        score += 5
        inconsistencies.append("No declared weight provided for this shipment")

    score = min(score, 100.0)

    if score >= 70:
        level = "critical"
    elif score >= 45:
        level = "high"
    elif score >= 20:
        level = "medium"
    else:
        level = "low"

    if not reasons:
        reasons.append("No prohibited items detected in X-ray scan")

    return level, round(score, 1), reasons, inconsistencies
