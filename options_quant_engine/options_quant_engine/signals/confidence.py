from __future__ import annotations

from typing import Any

import numpy as np


class ConfidenceEngine:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def compute(
        self,
        feature_agreement: float,
        model_agreement: float,
        regime_stability: float,
        data_quality: float,
        volatility: float,
        event_risk: float,
    ) -> float:
        c = self.config.get("confidence", {})
        agreement_w = float(c.get("agreement_weight", 0.25))
        regime_w = float(c.get("regime_stability_weight", 0.20))
        data_w = float(c.get("data_quality_weight", 0.20))
        vol_w = float(c.get("volatility_penalty_weight", 0.20))
        event_w = float(c.get("event_penalty_weight", 0.15))

        agreement = 0.5 * (feature_agreement + model_agreement)
        vol_penalty = np.clip(volatility, 0.0, 1.0)
        event_penalty = np.clip(event_risk, 0.0, 1.0)

        raw = (
            agreement_w * agreement
            + regime_w * np.clip(regime_stability, 0.0, 1.0)
            + data_w * np.clip(data_quality, 0.0, 1.0)
            - vol_w * vol_penalty
            - event_w * event_penalty
        )
        return float(np.clip((raw + 1.0) / 2.0, 0.0, 1.0))
