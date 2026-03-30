from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


class EnsembleModel:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def directional_score(self, row: pd.Series) -> tuple[float, dict[str, float], float]:
        weights = self.config.get("directional", {}).get("model_weights", {})
        component = {
            "trend": float(row.get("trend_strength", 0.0)),
            "momentum": float(row.get("momentum_multi_horizon", 0.0)),
            "mean_reversion": -float(row.get("mean_reversion_zscore", 0.0)),
            "carry": float(row.get("carry_proxy", 0.0)),
            "macro": float(row.get("risk_on_off_proxy", 0.0)),
        }
        wsum = sum(float(weights.get(k, 0.0)) for k in component)
        score = 0.0
        if wsum > 0:
            score = sum(component[k] * float(weights.get(k, 0.0)) for k in component) / wsum
        normalized = float(np.tanh(score))
        signs = [np.sign(v) for v in component.values() if abs(v) > 1e-12]
        agreement = float((abs(sum(signs)) / len(signs))) if signs else 0.0
        return normalized, component, agreement

    def relative_value_score(self, row_a: pd.Series, row_b: pd.Series) -> tuple[float, dict[str, float], float]:
        weights = self.config.get("relative_value", {}).get("model_weights", {})
        spread = float(row_a.get("mean_reversion_zscore", 0.0) - row_b.get("mean_reversion_zscore", 0.0))
        mom_diff = float(row_a.get("momentum_multi_horizon", 0.0) - row_b.get("momentum_multi_horizon", 0.0))
        carry_diff = float(row_a.get("carry_proxy", 0.0) - row_b.get("carry_proxy", 0.0))
        component = {"spread": spread, "momentum_diff": mom_diff, "carry_diff": carry_diff}
        wsum = sum(float(weights.get(k, 0.0)) for k in component)
        score = 0.0
        if wsum > 0:
            score = sum(component[k] * float(weights.get(k, 0.0)) for k in component) / wsum
        normalized = float(np.tanh(score))
        signs = [np.sign(v) for v in component.values() if abs(v) > 1e-12]
        agreement = float((abs(sum(signs)) / len(signs))) if signs else 0.0
        return normalized, component, agreement
