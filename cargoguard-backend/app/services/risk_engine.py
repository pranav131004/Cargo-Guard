"""
Risk engine.

Combines AI detection results with declared shipment info to produce a
risk level, numeric score, and human-readable reasons/inconsistencies.

This logic is intentionally simple and rule-based right now (explainable,
easy to tune). It can later be swapped for a weighted model or ML
classifier without changing its input/output shape.
"""
from typing import Any, Dict, Iterable, List, Tuple

from app.services.detection_service import DetectionDict


# Signals the rules score on. Used by the explanation (Shapley values).
SIGNAL_PROHIBITED = "prohibited_items"
SIGNAL_HIGH_CONFIDENCE = "high_confidence_detections"
SIGNAL_DECLARATION_MISMATCH = "declaration_mismatch"
SIGNAL_MISSING_WEIGHT = "missing_declared_weight"

SIGNAL_LABELS = {
    SIGNAL_PROHIBITED: "Prohibited items detected",
    SIGNAL_HIGH_CONFIDENCE: "High-confidence detections (85%+)",
    SIGNAL_DECLARATION_MISMATCH: "Scan does not match declared category",
    SIGNAL_MISSING_WEIGHT: "No declared weight",
}

MAX_SCORE = 100.0


def score_rules(
    detections: List[DetectionDict],
    declared_category: str | None,
    declared_weight_kg: float | None,
) -> Tuple[Dict[str, float], List[str], List[str]]:
    """
    Applies the rules and returns (points per signal, reasons, inconsistencies).
    The risk score is the sum of the points, capped at 100.
    Only signals that fired are included.
    """
    points: Dict[str, float] = {}
    reasons: List[str] = []
    inconsistencies: List[str] = []

    prohibited = [d for d in detections if d["is_prohibited"]]
    benign = [d for d in detections if not d["is_prohibited"]]

    # --- Rule 1: prohibited items are the biggest risk driver ---
    if prohibited:
        points[SIGNAL_PROHIBITED] = 40.0 * len(prohibited)
        for d in prohibited:
            reasons.append(
                f"Detected prohibited item '{d['item_label']}' with {int(d['confidence'] * 100)}% confidence"
            )

    # --- Rule 2: high-confidence detections in general raise score slightly ---
    high_conf = [d for d in detections if d["confidence"] >= 0.85]
    if high_conf:
        points[SIGNAL_HIGH_CONFIDENCE] = 5.0 * len(high_conf)

    # --- Rule 3: cross-check detected item categories vs declared category ---
    if declared_category and benign:
        declared_lower = declared_category.lower()
        mismatched = [d for d in benign if declared_lower not in d["item_label"].lower()]
        if mismatched and len(mismatched) == len(benign):
            points[SIGNAL_DECLARATION_MISMATCH] = 15.0
            inconsistencies.append(
                f"Declared cargo category is '{declared_category}' but scan shows items "
                f"like '{mismatched[0]['item_label']}', which doesn't match the declaration"
            )

    # --- Rule 4: no declared weight at all is a minor red flag ---
    if declared_weight_kg is None:
        points[SIGNAL_MISSING_WEIGHT] = 5.0
        inconsistencies.append("No declared weight provided for this shipment")

    return points, reasons, inconsistencies


def assess_risk(
    detections: List[DetectionDict],
    declared_category: str | None,
    declared_weight_kg: float | None,
) -> Tuple[str, float, List[str], List[str]]:
    """
    Returns: (risk_level, risk_score, reasons, inconsistencies)
    """
    points, reasons, inconsistencies = score_rules(
        detections, declared_category, declared_weight_kg
    )

    score = min(sum(points.values()), MAX_SCORE)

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


# =====================================================
# FINAL VERDICT
# =====================================================

VERDICT_SAFE = "SAFE"
VERDICT_SUSPICIOUS = "SUSPICIOUS"
VERDICT_MANUAL_INSPECTION = "MANUAL_INSPECTION"
VERDICTS = (VERDICT_SAFE, VERDICT_SUSPICIOUS, VERDICT_MANUAL_INSPECTION)


def _field(det: Any, name: str) -> Any:
    """Read a field from a detection dict or a Detection DB row."""
    if isinstance(det, dict):
        return det[name]
    return getattr(det, name)


def decide_verdict(
    detections: Iterable[Any],
    risk_level: str,
    suspicious_confidence: float = 0.5,
) -> Tuple[str, str]:
    """
    Turns detections + the existing risk level into one final verdict.

    Rules, in order (the first match wins):
      1. A prohibited item with confidence >= suspicious_confidence -> SUSPICIOUS
      2. risk_level "high" or "critical"                             -> SUSPICIOUS
      3. A prohibited item below that confidence                     -> MANUAL_INSPECTION
      4. risk_level "medium"                                         -> MANUAL_INSPECTION
      5. Otherwise                                                   -> SAFE

    Works with detection dicts (from run_detection) and Detection DB rows,
    so the same verdict is returned on upload and when results are re-read.
    Returns: (verdict, reason)
    """
    prohibited = [d for d in detections if _field(d, "is_prohibited")]
    confident = [d for d in prohibited if float(_field(d, "confidence")) >= suspicious_confidence]
    level = (risk_level or "").lower()

    if confident:
        top = max(confident, key=lambda d: float(_field(d, "confidence")))
        return VERDICT_SUSPICIOUS, (
            f"Prohibited item '{_field(top, 'item_label')}' detected with "
            f"{int(float(_field(top, 'confidence')) * 100)}% confidence"
        )
    if level in ("high", "critical"):
        return VERDICT_SUSPICIOUS, f"Overall risk level is {level}"
    if prohibited:
        top = max(prohibited, key=lambda d: float(_field(d, "confidence")))
        return VERDICT_MANUAL_INSPECTION, (
            f"Possible prohibited item '{_field(top, 'item_label')}' with low confidence "
            f"({int(float(_field(top, 'confidence')) * 100)}%); an officer should check it"
        )
    if level == "medium":
        return VERDICT_MANUAL_INSPECTION, "Medium risk (for example a declaration mismatch); an officer should check it"
    return VERDICT_SAFE, "No prohibited items detected and overall risk is low"
