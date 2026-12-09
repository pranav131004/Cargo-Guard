"""Tests for the final SAFE / SUSPICIOUS / MANUAL_INSPECTION verdict."""
from types import SimpleNamespace

import pytest

from app.schemas.schemas import AnalysisResult
from app.services.risk_engine import (
    VERDICT_MANUAL_INSPECTION,
    VERDICT_SAFE,
    VERDICT_SUSPICIOUS,
    assess_risk,
    decide_verdict,
)


def _det(label="Straight_Knife", conf=0.9, prohibited=True):
    return {
        "item_label": label,
        "confidence": conf,
        "bbox_x": 0.1,
        "bbox_y": 0.1,
        "bbox_width": 0.2,
        "bbox_height": 0.2,
        "is_prohibited": prohibited,
    }


def test_no_detections_low_risk_is_safe():
    verdict, reason = decide_verdict([], "low")
    assert verdict == VERDICT_SAFE
    assert reason


def test_confident_prohibited_item_is_suspicious_and_names_item():
    verdict, reason = decide_verdict([_det("Scissor", 0.81)], "medium")
    assert verdict == VERDICT_SUSPICIOUS
    assert "Scissor" in reason and "81%" in reason


def test_low_confidence_prohibited_item_needs_manual_inspection():
    verdict, reason = decide_verdict([_det("Utility_Knife", 0.3)], "medium")
    assert verdict == VERDICT_MANUAL_INSPECTION
    assert "Utility_Knife" in reason


def test_high_or_critical_risk_is_suspicious_even_without_confident_item():
    assert decide_verdict([], "high")[0] == VERDICT_SUSPICIOUS
    assert decide_verdict([], "CRITICAL")[0] == VERDICT_SUSPICIOUS


def test_medium_risk_without_prohibited_items_needs_manual_inspection():
    assert decide_verdict([], "medium")[0] == VERDICT_MANUAL_INSPECTION


def test_threshold_is_inclusive_and_configurable():
    assert decide_verdict([_det(conf=0.5)], "low")[0] == VERDICT_SUSPICIOUS
    assert decide_verdict([_det(conf=0.5)], "low", suspicious_confidence=0.7)[0] == (
        VERDICT_MANUAL_INSPECTION
    )


def test_benign_detections_do_not_trigger_verdict():
    assert decide_verdict([_det("electronics", 0.99, prohibited=False)], "low")[0] == VERDICT_SAFE


def test_picks_most_confident_item_for_reason():
    _, reason = decide_verdict([_det("Scissor", 0.6), _det("Folding_Knife", 0.95)], "high")
    assert "Folding_Knife" in reason


def test_works_with_db_rows_as_well_as_dicts():
    row = SimpleNamespace(item_label="Straight_Knife", confidence=0.9, is_prohibited=True)
    assert decide_verdict([row], "medium")[0] == VERDICT_SUSPICIOUS


def test_one_knife_with_declared_weight_is_medium_risk_but_suspicious():
    # Existing rules are unchanged: one knife at 80% scores 40 -> "medium".
    level, score, _, _ = assess_risk([_det(conf=0.8)], None, 120.0)
    assert (level, score) == ("medium", 40.0)
    # The verdict still flags it, which is why it is decided separately.
    assert decide_verdict([_det(conf=0.8)], level)[0] == VERDICT_SUSPICIOUS


def test_analysis_result_verdict_fields_are_optional():
    fields = AnalysisResult.model_fields
    assert "verdict" in fields and not fields["verdict"].is_required()
    assert "verdict_reason" in fields and not fields["verdict_reason"].is_required()


@pytest.mark.parametrize("level", ["low", "medium", "high", "critical"])
def test_verdict_is_always_one_of_three(level):
    assert decide_verdict([], level)[0] in (
        VERDICT_SAFE,
        VERDICT_SUSPICIOUS,
        VERDICT_MANUAL_INSPECTION,
    )
