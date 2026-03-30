from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from options_quant_engine.schemas import RegimeState


class RegimeEngine:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def detect(self, features: pd.DataFrame) -> RegimeState:
        if features.empty:
            return RegimeState("neutral", "normal", "neutral", "risk_on", "neutral", 0.0)

        row = features.iloc[-1]
        trend = self._trend_regime(row)
        vol = self._vol_regime(features)
        dollar = self._dollar_regime(row)
        risk = self._risk_regime(row, vol)
        combined = self._combine(trend, vol, dollar, risk)
        stability = self._stability(features)
        return RegimeState(trend, vol, dollar, risk, combined, stability)

    def _trend_regime(self, row: pd.Series) -> str:
        score = float(row.get("trend_strength", 0.0))
        th = float(self.config.get("trend", {}).get("slope_threshold", 0.0005))
        band = float(self.config.get("trend", {}).get("mr_band", 0.003))
        if score > th:
            return "trend"
        if score < -band:
            return "mean_reversion"
        return "neutral"

    def _vol_regime(self, features: pd.DataFrame) -> str:
        vol = features.get("realized_vol", pd.Series(0.0, index=features.index)).fillna(0.0)
        cur = float(vol.iloc[-1])
        ql = float(vol.quantile(self.config.get("volatility", {}).get("low_quantile", 0.3)))
        qh = float(vol.quantile(self.config.get("volatility", {}).get("high_quantile", 0.7)))
        qs = float(vol.quantile(self.config.get("volatility", {}).get("stress_quantile", 0.9)))
        if cur >= qs:
            return "stress"
        if cur >= qh:
            return "high"
        if cur <= ql:
            return "low"
        return "normal"

    def _dollar_regime(self, row: pd.Series) -> str:
        usd = float(row.get("usd_strength_score", 0.0))
        band = float(self.config.get("dollar", {}).get("neutral_band", 0.2))
        if usd > band:
            return "strengthening"
        if usd < -band:
            return "weakening"
        return "neutral"

    def _risk_regime(self, row: pd.Series, vol_regime: str) -> str:
        risk_score = float(row.get("risk_on_off_proxy", 0.0))
        threshold = float(self.config.get("risk", {}).get("risk_off_equity_threshold", -0.01))
        if vol_regime == "stress":
            return "stressed"
        if risk_score < threshold:
            return "risk_off"
        return "risk_on"

    def _combine(self, trend: str, vol: str, dollar: str, risk: str) -> str:
        if vol == "stress" or risk == "stressed":
            return "defensive"
        if trend == "trend" and risk == "risk_on":
            return "pro_trend"
        if trend == "mean_reversion" and risk != "stressed":
            return "mean_revert"
        if dollar == "strengthening":
            return "usd_dominant"
        return "neutral"

    def _stability(self, features: pd.DataFrame) -> float:
        cols = [c for c in ["trend_strength", "realized_vol", "usd_strength_score", "risk_on_off_proxy"] if c in features]
        if not cols:
            return 0.0
        tail = features[cols].tail(10)
        vol = float(tail.std().mean())
        return float(np.clip(1.0 - vol, 0.0, 1.0))
