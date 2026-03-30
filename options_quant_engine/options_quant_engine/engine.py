from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from options_quant_engine.features.pipeline import FeaturePipeline
from options_quant_engine.ingestion.adapters import (
    BreezeAdapter,
    FreeFXAdapter,
    MockAdapter,
    NSEAdapter,
    RBIAdapter,
    ZerodhaAdapter,
)
from options_quant_engine.ingestion.router import DataSourceRouter
from options_quant_engine.integration.hooks import IntegrationHooks
from options_quant_engine.models.ensemble import EnsembleModel
from options_quant_engine.models.relative_value import RelativeValueModel
from options_quant_engine.outputs.formatter import OutputFormatter
from options_quant_engine.preprocessing.cleaning import preprocess_market_data
from options_quant_engine.regime.engine import RegimeEngine
from options_quant_engine.risk.engine import RiskEngine
from options_quant_engine.schemas import SignalPayload
from options_quant_engine.signals.confidence import ConfidenceEngine
from options_quant_engine.signals.engine import SignalEngine
from options_quant_engine.utils.config import load_all_configs


class OptionsQuantEngine:
    def __init__(self, config_dir: str | Path = "config") -> None:
        self.config = load_all_configs(config_dir)
        self.adapters = {
            "breeze": BreezeAdapter(),
            "zerodha": ZerodhaAdapter(),
            "nse": NSEAdapter(),
            "rbi": RBIAdapter(),
            "freefx": FreeFXAdapter(),
            "mock": MockAdapter(),
        }
        self.router = DataSourceRouter(self.adapters, self.config["data_sources"])
        self.features = FeaturePipeline(self.config["features"])
        self.regimes = RegimeEngine(self.config["regimes"])
        self.models = EnsembleModel(self.config["models"])
        self.rv_model = RelativeValueModel(lookback=int(self.config["models"].get("relative_value", {}).get("lookback", 60)))
        self.confidence = ConfidenceEngine(self.config["models"])
        self.signals = SignalEngine(engine_name=self.config["output"]["output"].get("engine_name", "options_quant_engine"))
        self.risk = RiskEngine(self.config["risk"])
        self.output = OutputFormatter(self.config["output"])
        self.integration = IntegrationHooks()

    def _asset_context(self, asset: str, start: datetime, end: datetime) -> dict[str, Any]:
        px_res = self.router.fetch_price_data(asset, start, end)
        macro_res = self.router.fetch_macro_data("macro_proxy", start, end)
        rate_res = self.router.fetch_rate_data(asset, start, end)

        if not px_res.success or px_res.data.empty:
            raise RuntimeError(f"No price data available for {asset}: {px_res.error}")

        df = px_res.data.join(macro_res.data, how="left").join(rate_res.data, how="left")
        if f"{asset}_rate" in df.columns:
            df["short_rate"] = df[f"{asset}_rate"]
        df["usd_rate"] = 0.045
        df["equity_proxy"] = df["close"].pct_change().rolling(5).mean().fillna(0.0)
        df["crude_proxy"] = (1.0 + df["close"].pct_change().fillna(0.0)).cumprod()
        df["emfx_proxy"] = df["close"].pct_change().fillna(0.0)

        clean = preprocess_market_data(df)
        feat = self.features.transform(clean)
        regime = self.regimes.detect(feat)
        return {
            "price": px_res,
            "macro": macro_res,
            "rate": rate_res,
            "clean": clean,
            "features": feat,
            "regime": regime,
        }

    def run_asset(self, asset: str, start: datetime, end: datetime) -> dict[str, Any]:
        ctx = self._asset_context(asset, start, end)
        px_res = ctx["price"]
        feat = ctx["features"]
        regime = ctx["regime"]
        row = feat.iloc[-1]

        score, model_drivers, model_agreement = self.models.directional_score(row)
        feature_agreement = float((row > 0).mean())
        data_quality = 1.0 if px_res.reliability == "high" else 0.8 if px_res.reliability == "medium" else 0.6
        volatility = float(min(1.0, row.get("realized_vol", 0.0)))
        event_risk = float(min(1.0, row.get("rbi_intervention_proxy", 0.0)))

        conf = self.confidence.compute(
            feature_agreement=feature_agreement,
            model_agreement=model_agreement,
            regime_stability=regime.stability,
            data_quality=data_quality,
            volatility=volatility,
            event_risk=event_risk,
        )

        sig: SignalPayload = self.signals.directional_signal(
            asset=asset,
            feature_row=row,
            regime=regime,
            score=score,
            confidence=conf,
            drivers=model_drivers,
            expected_volatility=float(row.get("realized_vol", 0.0)),
        )
        sig = self.risk.apply(
            signal=sig,
            regime=regime,
            reliability=px_res.reliability,
            liquidity_ok=True,
            event_risk=event_risk,
        )

        payload = self.output.to_json_payload(sig)
        summary = self.output.trader_summary(sig)
        dashboard = self.output.dashboard_payload(sig)
        hooks = self.integration.export_scores(feat, regime)

        return {
            "signal": payload,
            "summary": summary,
            "dashboard": dashboard,
            "integration_hooks": hooks,
            "source_usage": [u.__dict__ for u in self.router.usage_log],
        }

    def run_relative_value(self, asset_a: str, asset_b: str, start: datetime, end: datetime) -> dict[str, Any]:
        ctx_a = self._asset_context(asset_a, start, end)
        ctx_b = self._asset_context(asset_b, start, end)
        feat_a = ctx_a["features"]
        feat_b = ctx_b["features"]

        rv = self.rv_model.generate(
            asset_a=asset_a,
            asset_b=asset_b,
            prices_a=ctx_a["clean"]["close"],
            prices_b=ctx_b["clean"]["close"],
            features_a=feat_a,
            features_b=feat_b,
        )

        regime = ctx_a["regime"] if ctx_a["regime"].stability >= ctx_b["regime"].stability else ctx_b["regime"]
        driver_vals = [v for k, v in rv.drivers.items() if k != "hedge_ratio"]
        signs = [np.sign(v) for v in driver_vals if abs(v) > 1e-12]
        model_agreement = float(abs(sum(signs)) / len(signs)) if signs else 0.0
        feature_agreement = float((feat_a.iloc[-1] - feat_b.iloc[-1] > 0).mean())

        rel_map = {"high": 1.0, "medium": 0.8, "low": 0.6}
        q_a = rel_map.get(ctx_a["price"].reliability, 0.6)
        q_b = rel_map.get(ctx_b["price"].reliability, 0.6)
        data_quality = float((q_a + q_b) / 2.0)

        volatility = float(min(1.0, rv.expected_volatility))
        event_risk = float(
            min(
                1.0,
                (
                    float(feat_a.iloc[-1].get("rbi_intervention_proxy", 0.0))
                    + float(feat_b.iloc[-1].get("rbi_intervention_proxy", 0.0))
                )
                / 2.0,
            )
        )

        conf = self.confidence.compute(
            feature_agreement=feature_agreement,
            model_agreement=model_agreement,
            regime_stability=regime.stability,
            data_quality=data_quality,
            volatility=volatility,
            event_risk=event_risk,
        )

        sig = self.signals.relative_value_signal(
            long_asset=rv.long_asset,
            short_asset=rv.short_asset,
            regime=regime,
            score=rv.score,
            confidence=conf,
            drivers=rv.drivers,
            expected_volatility=rv.expected_volatility,
        )
        reliability = "high" if min(q_a, q_b) >= 1.0 else "medium" if min(q_a, q_b) >= 0.8 else "low"
        sig = self.risk.apply(
            signal=sig,
            regime=regime,
            reliability=reliability,
            liquidity_ok=True,
            event_risk=event_risk,
        )

        return {
            "relative_value_pair": f"{asset_a}:{asset_b}",
            "long": rv.long_asset,
            "short": rv.short_asset,
            "spread_score": rv.score,
            "hedge_ratio": rv.hedge_ratio,
            "spread_zscore": rv.spread_zscore,
            "signal": self.output.to_json_payload(sig),
            "summary": self.output.trader_summary(sig),
            "dashboard": self.output.dashboard_payload(sig),
        }
