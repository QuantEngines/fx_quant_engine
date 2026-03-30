from __future__ import annotations

import numpy as np
import pandas as pd

from options_quant_engine.features.base import registry


def _close(df: pd.DataFrame) -> pd.Series:
    if "close" in df.columns:
        return df["close"]
    numeric = df.select_dtypes(include="number")
    if numeric.empty:
        return pd.Series(0.0, index=df.index)
    return numeric.iloc[:, 0]


def returns(df: pd.DataFrame, cfg: dict) -> pd.Series:
    return _close(df).pct_change().fillna(0.0)


def moving_averages(df: pd.DataFrame, cfg: dict) -> pd.Series:
    w = cfg["windows"]["medium"]
    c = _close(df)
    return (c / c.rolling(w).mean() - 1.0).fillna(0.0)


def breakouts(df: pd.DataFrame, cfg: dict) -> pd.Series:
    w = cfg["windows"]["long"]
    c = _close(df)
    high = c.rolling(w).max()
    low = c.rolling(w).min()
    rng = (high - low).replace(0.0, np.nan)
    return ((c - low) / rng).fillna(0.5)


def trend_strength(df: pd.DataFrame, cfg: dict) -> pd.Series:
    w = cfg["windows"]["medium"]
    r = returns(df, cfg)
    return (r.rolling(w).mean() / (r.rolling(w).std() + 1e-9)).fillna(0.0)


def momentum_multi_horizon(df: pd.DataFrame, cfg: dict) -> pd.Series:
    c = _close(df)
    s = cfg["windows"]["short"]
    m = cfg["windows"]["medium"]
    l = cfg["windows"]["long"]
    return ((c.pct_change(s) + c.pct_change(m) + c.pct_change(l)) / 3.0).fillna(0.0)


def momentum_persistence(df: pd.DataFrame, cfg: dict) -> pd.Series:
    r = returns(df, cfg)
    return r.rolling(cfg["windows"]["short"]).apply(lambda x: float((x > 0).mean()), raw=False).fillna(0.5)


def momentum_acceleration(df: pd.DataFrame, cfg: dict) -> pd.Series:
    m = momentum_multi_horizon(df, cfg)
    return m.diff().fillna(0.0)


def mean_reversion_zscore(df: pd.DataFrame, cfg: dict) -> pd.Series:
    c = _close(df)
    w = cfg["windows"]["medium"]
    m = c.rolling(w).mean()
    s = c.rolling(w).std()
    return ((c - m) / (s + 1e-9)).fillna(0.0)


def bollinger_position(df: pd.DataFrame, cfg: dict) -> pd.Series:
    z = mean_reversion_zscore(df, cfg)
    return (z / 2.0).clip(-1, 1)


def realized_vol(df: pd.DataFrame, cfg: dict) -> pd.Series:
    r = returns(df, cfg)
    return (r.rolling(cfg["windows"]["medium"]).std() * np.sqrt(252)).fillna(0.0)


def atr_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    c = _close(df)
    return c.diff().abs().rolling(cfg["windows"]["short"]).mean().fillna(0.0)


def vol_regime_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    vol = realized_vol(df, cfg)
    return (vol / (vol.rolling(cfg["windows"]["long"]).mean() + 1e-9)).fillna(1.0)


def carry_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    short_r = df.get("short_rate", pd.Series(0.05, index=df.index))
    usd_r = df.get("usd_rate", pd.Series(0.045, index=df.index))
    return (short_r - usd_r).fillna(0.0)


def usd_strength_score(df: pd.DataFrame, cfg: dict) -> pd.Series:
    r = returns(df, cfg)
    return (-r.rolling(cfg["windows"]["medium"]).mean()).fillna(0.0)


def risk_on_off_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    eq = df.get("equity_proxy", returns(df, cfg)).fillna(0.0)
    vix = df.get("vix_proxy", realized_vol(df, cfg)).fillna(0.0)
    return (eq - vix).fillna(0.0)


def inr_crude_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    crude = df.get("crude_proxy", pd.Series(0.0, index=df.index))
    return crude.pct_change().fillna(0.0)


def em_stress_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    em = df.get("emfx_proxy", returns(df, cfg)).fillna(0.0)
    return (-em.rolling(cfg["windows"]["medium"]).mean()).fillna(0.0)


def inr_vol_clustering(df: pd.DataFrame, cfg: dict) -> pd.Series:
    r = returns(df, cfg)
    return r.abs().rolling(cfg["windows"]["short"]).mean().fillna(0.0)


def rbi_intervention_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    z = mean_reversion_zscore(df, cfg)
    return (z.abs() > 2.0).astype(float)


def cross_asset_bond_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    y = df.get("bond_yield_proxy", pd.Series(0.0, index=df.index))
    return y.diff().fillna(0.0)


def cross_asset_commodity_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    g = df.get("gold_proxy", pd.Series(0.0, index=df.index))
    o = df.get("oil_proxy", pd.Series(0.0, index=df.index))
    return (g.pct_change().fillna(0.0) + o.pct_change().fillna(0.0)) / 2.0


def cross_asset_equity_proxy(df: pd.DataFrame, cfg: dict) -> pd.Series:
    e = df.get("equity_proxy", pd.Series(0.0, index=df.index))
    return e.pct_change().fillna(0.0)


def register_builtin_features() -> None:
    registry.register("returns", returns)
    registry.register("moving_averages", moving_averages)
    registry.register("breakouts", breakouts)
    registry.register("trend_strength", trend_strength)
    registry.register("momentum_multi_horizon", momentum_multi_horizon)
    registry.register("momentum_persistence", momentum_persistence)
    registry.register("momentum_acceleration", momentum_acceleration)
    registry.register("mean_reversion_zscore", mean_reversion_zscore)
    registry.register("bollinger_position", bollinger_position)
    registry.register("realized_vol", realized_vol)
    registry.register("atr_proxy", atr_proxy)
    registry.register("vol_regime_proxy", vol_regime_proxy)
    registry.register("carry_proxy", carry_proxy)
    registry.register("usd_strength_score", usd_strength_score)
    registry.register("risk_on_off_proxy", risk_on_off_proxy)
    registry.register("inr_crude_proxy", inr_crude_proxy)
    registry.register("em_stress_proxy", em_stress_proxy)
    registry.register("inr_vol_clustering", inr_vol_clustering)
    registry.register("rbi_intervention_proxy", rbi_intervention_proxy)
    registry.register("cross_asset_bond_proxy", cross_asset_bond_proxy)
    registry.register("cross_asset_commodity_proxy", cross_asset_commodity_proxy)
    registry.register("cross_asset_equity_proxy", cross_asset_equity_proxy)
