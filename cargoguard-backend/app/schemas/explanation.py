from typing import List

from pydantic import BaseModel


class SignalContribution(BaseModel):
    signal: str
    label: str
    rule_points: float      # points the rule adds on its own
    contribution: float     # Shapley value: its fair share of the final score
    percent_of_score: float  # share of the final score, 0-100


class RiskExplanation(BaseModel):
    """
    Why the risk score is what it is. Contributions add up exactly to
    risk_score (base 0). Computed from the rule engine, not a trained model.
    """
    method: str
    base_score: float
    risk_score: float
    contributions: List[SignalContribution]
    note: str
