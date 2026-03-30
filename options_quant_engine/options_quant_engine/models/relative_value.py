from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class RelativeValueResult:
    score: float
    hedge_ratio: float
    spread_zscore: float
    expected_volatility: float
    drivers: dict[str, float]
    long_asset: str
    short_asset: str


class RelativeValueModel:
    def __init__(self, lookback: int = 60) -> None:
        self.lookback = lookback

    def generate(
        self,
        asset_a: str,
        asset_b: str,
        prices_a: pd.Series,
        prices_b: pd.Series,
        features_a: pd.DataFrame,
        features_b: pd.DataFrame,
    ) -> RelativeValueResult:
        pa, pb = self._align(prices_a, prices_b)
        la = np.log(pa)
        lb = np.log(pb)

        hedge_ratio = self._hedge_ratio(la.tail(self.lookback), lb.tail(self.lookback))
        spread = la - hedge_ratio * lb

        window = max(20, self.lookback // 2)
        zscore = self._zscore(spread, window=window)
        spread_z = float(zscore.iloc[-1]) if len(zscore) else 0.0

        row_a = features_a.iloc[-1]
        row_b = features_b.iloc[-1]
        momentum_diff = float(row_a.get("momentum_multi_horizon", 0.0) - row_b.get("momentum_multi_horizon", 0.0))
        carry_diff = float(row_a.get("carry_proxy", 0.0) - row_b.get("carry_proxy", 0.0))

        # Mean-reversion spread score with feature differentials.
        raw = -0.60 * spread_z + 0.25 * momentum_diff + 0.15 * carry_diff
        score = float(np.tanh(raw))

        if score >= 0:
            long_asset, short_asset = asset_a, asset_b
        else:
            long_asset, short_asset = asset_b, asset_a

        expected_vol = float(spread.diff().tail(window).std() * np.sqrt(252.0)) if len(spread) > 2 else 0.0
        drivers = {
            "spread_zscore": spread_z,
            "momentum_diff": momentum_diff,
            "carry_diff": carry_diff,
            "hedge_ratio": float(hedge_ratio),
        }
        return RelativeValueResult(
            score=abs(score),
            hedge_ratio=float(hedge_ratio),
            spread_zscore=spread_z,
            expected_volatility=max(expected_vol, 0.0),
            drivers=drivers,
            long_asset=long_asset,
            short_asset=short_asset,
        )

    @staticmethod
    def _align(a: pd.Series, b: pd.Series) -> tuple[pd.Series, pd.Series]:
        joined = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
        return joined["a"], joined["b"]

    @staticmethod
    def _hedge_ratio(a: pd.Series, b: pd.Series) -> float:
        denom = float(np.var(b))
        if abs(denom) < 1e-12:
            return 1.0
        return float(np.cov(a, b)[0, 1] / denom)

    @staticmethod
    def _zscore(series: pd.Series, window: int) -> pd.Series:
        mu = series.rolling(window).mean()
        sigma = series.rolling(window).std()
        return ((series - mu) / (sigma + 1e-9)).fillna(0.0)
