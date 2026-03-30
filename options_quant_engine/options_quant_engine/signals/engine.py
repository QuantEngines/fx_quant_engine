from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from options_quant_engine.schemas import RegimeState, SignalPayload


class SignalEngine:
    def __init__(self, engine_name: str = "options_quant_engine") -> None:
        self.engine_name = engine_name

    def directional_signal(
        self,
        asset: str,
        feature_row: pd.Series,
        regime: RegimeState,
        score: float,
        confidence: float,
        drivers: dict[str, float],
        expected_volatility: float,
    ) -> SignalPayload:
        direction = self._direction(asset, score)
        return SignalPayload(
            engine=self.engine_name,
            timestamp=datetime.now(timezone.utc).isoformat(),
            asset=asset,
            signal_type="directional",
            signal_direction=direction,
            signal_strength=float(np.clip(abs(score), 0.0, 1.0)),
            confidence=float(np.clip(confidence, 0.0, 1.0)),
            regime=regime.__dict__,
            expected_volatility=float(max(0.0, expected_volatility)),
            risk_flags=[],
            drivers={k: float(v) for k, v in drivers.items()},
            recommended_action="hold",
            position_sizing_multiplier=0.0,
        )

    def relative_value_signal(
        self,
        long_asset: str,
        short_asset: str,
        regime: RegimeState,
        score: float,
        confidence: float,
        drivers: dict[str, float],
        expected_volatility: float,
    ) -> SignalPayload:
        direction = f"long_{long_asset}_vs_{short_asset}"
        asset = f"{long_asset}:{short_asset}"
        return SignalPayload(
            engine=self.engine_name,
            timestamp=datetime.now(timezone.utc).isoformat(),
            asset=asset,
            signal_type="relative_value",
            signal_direction=direction,
            signal_strength=float(np.clip(abs(score), 0.0, 1.0)),
            confidence=float(np.clip(confidence, 0.0, 1.0)),
            regime=regime.__dict__,
            expected_volatility=float(max(0.0, expected_volatility)),
            risk_flags=[],
            drivers={k: float(v) for k, v in drivers.items()},
            recommended_action="hold",
            position_sizing_multiplier=0.0,
        )

    def _direction(self, asset: str, score: float) -> str:
        if asset.startswith("USD"):
            return "long_usd" if score >= 0 else "short_usd"
        return "long_base" if score >= 0 else "short_base"
