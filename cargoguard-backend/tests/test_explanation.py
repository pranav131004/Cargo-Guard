"""Tests for the risk explanation (exact Shapley values over the rules)."""
from types import SimpleNamespace

import pytest

from app.services.explanation_service import detections_as_dicts, explain_risk, shapley_values
from app.services.risk_engine import assess_risk


def _det(label="Straight_Knife", conf=0.9, prohibited=True):
    return {
        "item_label": label, "confidence": conf,
        "bbox_x": 0.1, "bbox_y": 0.1, "bbox_width": 0.2, "bbox_height": 0.2,
        "is_prohibited": prohibited,
    }


def _original_assess_risk(detections, declared_category, declared_weight_kg):
    """The risk engine exactly as it was before the refactor (oracle)."""
    score = 0.0
    reasons, inconsistencies = [], []
    prohibited = [d for d in detections if d["is_prohibited"]]
    benign = [d for d in detections if not d["is_prohibited"]]
    if prohibited:
        score += 40 * len(prohibited)
        for d in prohibited:
            reasons.append(
                f"Detected prohibited item '{d['item_label']}' with {int(d['confidence'] * 100)}% confidence"
            )
    high_conf = [d for d in detections if d["confidence"] >= 0.85]
    if high_conf:
        score += 5 * len(high_conf)
    if declared_category and benign:
        declared_lower = declared_category.lower()
        mismatched = [d for d in benign if declared_lower not in d["item_label"].lower()]
        if mismatched and len(mismatched) == len(benign):
            score += 15
            inconsistencies.append(
                f"Declared cargo category is '{declared_category}' but scan shows items "
                f"like '{mismatched[0]['item_label']}', which doesn't match the declaration"
            )
    if declared_weight_kg is None:
        score += 5
        inconsistencies.append("No declared weight provided for this shipment")
    score = min(score, 100.0)
    level = "critical" if score >= 70 else "high" if score >= 45 else "medium" if score >= 20 else "low"
    if not reasons:
        reasons.append("No prohibited items detected in X-ray scan")
    return level, round(score, 1), reasons, inconsistencies


CASES = [
    ([], None, None),
    ([], "electronics", 10.0),
    ([_det(conf=0.8)], None, 120.0),
    ([_det(conf=0.95)], "electronics", None),
    ([_det(conf=0.95), _det("Scissor", 0.9), _det("Utility_Knife", 0.4)], None, None),
    ([_det("electronics", 0.9, False), _det("textiles", 0.5, False)], "machinery", 5.0),
    ([_det("electronics", 0.9, False)], "electronics", None),
    ([_det(conf=0.99)] * 4, "food", None),
]


@pytest.mark.parametrize("dets,cat,weight", CASES)
def test_risk_engine_output_is_unchanged(dets, cat, weight):
    assert assess_risk(dets, cat, weight) == _original_assess_risk(dets, cat, weight)


@pytest.mark.parametrize("dets,cat,weight", CASES)
def test_contributions_add_up_to_risk_score(dets, cat, weight):
    _, score, _, _ = assess_risk(dets, cat, weight)
    exp = explain_risk(dets, cat, weight)
    assert exp.risk_score == score
    assert sum(c.contribution for c in exp.contributions) == pytest.approx(score, abs=0.05)


def test_without_cap_contribution_equals_rule_points():
    exp = explain_risk([_det(conf=0.95)], None, None)  # 40 + 5 + 5 = 50
    by_signal = {c.signal: c for c in exp.contributions}
    assert by_signal["prohibited_items"].contribution == 40
    assert by_signal["high_confidence_detections"].contribution == 5
    assert by_signal["missing_declared_weight"].contribution == 5
    assert exp.contributions[0].signal == "prohibited_items"  # biggest first
    assert by_signal["prohibited_items"].percent_of_score == 80.0


def test_cap_is_shared_fairly():
    # 3 knives at 95%: 120 + 15 + 5 = 140 points, capped to 100
    exp = explain_risk([_det(conf=0.95)] * 3, None, None)
    assert exp.risk_score == 100
    by_signal = {c.signal: c for c in exp.contributions}
    assert by_signal["prohibited_items"].rule_points == 120
    assert by_signal["prohibited_items"].contribution < 120
    assert sum(c.contribution for c in exp.contributions) == pytest.approx(100, abs=0.05)


def test_shapley_known_values():
    # v = min(a+b, 100), a=80, b=60 -> phi_a = (80 + (100-60))/2 = 60, phi_b = 40
    phi = shapley_values({"a": 80.0, "b": 60.0})
    assert phi["a"] == pytest.approx(60)
    assert phi["b"] == pytest.approx(40)


def test_no_signals_gives_empty_explanation():
    exp = explain_risk([], "electronics", 10.0)
    assert exp.risk_score == 0
    assert exp.contributions == []
    assert "not SHAP on a trained model" in exp.note


def test_db_rows_convert_to_rule_input():
    row = SimpleNamespace(
        item_label="Scissor", confidence="0.9", bbox_x=0, bbox_y=0,
        bbox_width=1, bbox_height=1, is_prohibited=True,
    )
    assert explain_risk(detections_as_dicts([row]), None, 1.0).risk_score == 45
