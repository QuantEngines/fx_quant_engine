from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from options_quant_engine.schemas import RegimeState, SignalPayload
from options_quant_engine.utils.time import is_within_market_hours


class RiskEngine:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config.get("risk", {})

    def apply(self, signal: SignalPayload, regime: RegimeState, reliability: str, liquidity_ok: bool, event_risk: float) -> SignalPayload:
        penalties = self.config.get("data_reliability_penalty", {})
        rel_mult = float(penalties.get(reliability, 0.6))
        size = signal.signal_strength * signal.confidence * rel_mult

        if regime.volatility in {"high", "stress"}:
            size *= float(self.config.get("stressed_regime_multiplier", 0.5))
            signal.risk_flags.append("high_volatility_regime")

        if not liquidity_ok:
            size *= float(self.config.get("illiquid_market_multiplier", 0.6))
            signal.risk_flags.append("liquidity_constraint")

        if event_risk > 0.6:
            size *= 0.5
            signal.risk_flags.append("event_risk_high")

        if not self._market_open_now():
            signal.risk_flags.append("outside_primary_market_hours")
            size *= 0.8

        signal.position_sizing_multiplier = max(0.0, min(size, 1.0))
        signal.recommended_action = self._action(signal.position_sizing_multiplier)
        return signal

    def _market_open_now(self) -> bool:
        now = datetime.now(timezone.utc)
        open_utc = self.config.get("market_hours", {}).get("inr_derivatives_open_utc", "03:45")
        close_utc = self.config.get("market_hours", {}).get("inr_derivatives_close_utc", "10:00")
        return is_within_market_hours(now, open_utc, close_utc)

    @staticmethod
    def _action(size: float) -> str:
        if size >= 0.75:
            return "enter"
        if size >= 0.45:
            return "enter_small"
        if size >= 0.25:
            return "hold"
        if size > 0.0:
            return "reduce"
        return "no_trade"
