"""
Explains the risk score with exact Shapley values over the risk-engine rules.

Why not the SHAP library: the risk score is not a trained ML model, it is a
sum of rule points capped at 100 (see risk_engine.score_rules). For a sum,
each rule's Shapley value is exactly its own points, so a SHAP library would
only re-derive the rule table. The only case where they differ is when the
cap at 100 is hit; then the Shapley values share the cut fairly.

With at most 4 signals we compute the Shapley values exactly by going
through every subset (16 of them), with an empty-rule baseline of 0. The
contributions therefore always add up exactly to the risk score.

If a trained risk model replaces the rules later, swap this for TreeSHAP
on that model (see ssim-module/SHAP_FEASIBILITY_REPORT.md).
"""
from itertools import combinations
from math import factorial
from typing import Dict, List, Optional

from app.schemas.explanation import RiskExplanation, SignalContribution
from app.services.detection_service import DetectionDict
from app.services.risk_engine import MAX_SCORE, SIGNAL_LABELS, score_rules

METHOD = "shapley_over_rules"
NOTE = (
    "Exact Shapley values over the risk rules (baseline 0). The risk score is "
    "rule-based, so each value equals the rule's points unless the 100-point "
    "cap is reached. This is not SHAP on a trained model."
)


def _capped(total: float) -> float:
    return min(total, MAX_SCORE)


def shapley_values(points: Dict[str, float]) -> Dict[str, float]:
    """Exact Shapley values for v(S) = min(sum of points in S, 100)."""
    players = list(points)
    n = len(players)
    values: Dict[str, float] = {}
    for p in players:
        others = [q for q in players if q != p]
        phi = 0.0
        for size in range(len(others) + 1):
            weight = factorial(size) * factorial(n - size - 1) / factorial(n)
            for subset in combinations(others, size):
                base = sum(points[q] for q in subset)
                phi += weight * (_capped(base + points[p]) - _capped(base))
        values[p] = phi
    return values


def explain_risk(
    detections: List[DetectionDict],
    declared_category: Optional[str],
    declared_weight_kg: Optional[float],
) -> RiskExplanation:
    points, _, _ = score_rules(detections, declared_category, declared_weight_kg)
    risk_score = round(_capped(sum(points.values())), 1)
    phis = shapley_values(points)

    contributions = [
        SignalContribution(
            signal=signal,
            label=SIGNAL_LABELS.get(signal, signal),
            rule_points=round(points[signal], 2),
            contribution=round(phis[signal], 2),
            percent_of_score=round(100.0 * phis[signal] / risk_score, 1) if risk_score else 0.0,
        )
        for signal in points
    ]
    contributions.sort(key=lambda c: c.contribution, reverse=True)

    return RiskExplanation(
        method=METHOD,
        base_score=0.0,
        risk_score=risk_score,
        contributions=contributions,
        note=NOTE,
    )


def detections_as_dicts(rows) -> List[DetectionDict]:
    """Detection DB rows -> the dict shape the risk rules use."""
    return [
        {
            "item_label": r.item_label,
            "confidence": float(r.confidence),
            "bbox_x": float(r.bbox_x),
            "bbox_y": float(r.bbox_y),
            "bbox_width": float(r.bbox_width),
            "bbox_height": float(r.bbox_height),
            "is_prohibited": bool(r.is_prohibited),
        }
        for r in rows
    ]
