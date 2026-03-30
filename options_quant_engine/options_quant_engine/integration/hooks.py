from __future__ import annotations

import pandas as pd

from options_quant_engine.schemas import RegimeState


class IntegrationHooks:
    def export_scores(self, features: pd.DataFrame, regime: RegimeState) -> dict[str, float]:
        if features.empty:
            return {
                "usd_strength_score": 0.0,
                "inr_stress_score": 0.0,
                "carry_attractiveness": 0.0,
                "fx_volatility_stress": 0.0,
                "risk_on_off_score": 0.0,
            }
        row = features.iloc[-1]
        return {
            "usd_strength_score": float(row.get("usd_strength_score", 0.0)),
            "inr_stress_score": float(row.get("em_stress_proxy", 0.0) + row.get("inr_vol_clustering", 0.0)),
            "carry_attractiveness": float(row.get("carry_proxy", 0.0)),
            "fx_volatility_stress": float(row.get("realized_vol", 0.0)),
            "risk_on_off_score": float(row.get("risk_on_off_proxy", 0.0)),
            "regime_stability": float(regime.stability),
        }
