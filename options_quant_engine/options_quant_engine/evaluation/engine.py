from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from options_quant_engine.schemas import EvaluationReport


class Evaluator:
    def evaluate(
        self,
        signals: pd.DataFrame,
        forward_returns: pd.Series,
        regimes: pd.Series,
        feature_importance: dict[str, float],
    ) -> EvaluationReport:
        if signals.empty or forward_returns.empty:
            return EvaluationReport(
                generated_at=datetime.now(timezone.utc).isoformat(),
                hit_rate=0.0,
                avg_forward_return=0.0,
                regime_performance={},
                signal_decay={},
                feature_importance=feature_importance,
                drift_flags=["insufficient_data"],
                calibration_score=0.0,
            )

        aligned = signals.join(forward_returns.rename("fwd"), how="inner")
        aligned = aligned.join(regimes.rename("regime"), how="left").fillna("unknown")
        pred = np.sign(aligned["signal_strength"] * aligned.get("signal_sign", 1.0))
        realized = np.sign(aligned["fwd"])
        hit_rate = float((pred == realized).mean())
        avg_ret = float(aligned["fwd"].mean())

        regime_perf = {
            r: float(v)
            for r, v in aligned.groupby("regime")["fwd"].mean().to_dict().items()
        }

        signal_decay = {
            "1d": float(aligned["fwd"].mean()),
            "5d": float(aligned["fwd"].rolling(5).mean().dropna().mean() if len(aligned) >= 5 else 0.0),
            "20d": float(aligned["fwd"].rolling(20).mean().dropna().mean() if len(aligned) >= 20 else 0.0),
        }

        drift = []
        if abs(avg_ret) < 1e-4:
            drift.append("low_signal_edge")
        if hit_rate < 0.48:
            drift.append("hit_rate_deterioration")

        conf = aligned.get("confidence", pd.Series(0.5, index=aligned.index))
        calibration_score = float(np.clip(1.0 - abs(conf.mean() - hit_rate), 0.0, 1.0))

        return EvaluationReport(
            generated_at=datetime.now(timezone.utc).isoformat(),
            hit_rate=hit_rate,
            avg_forward_return=avg_ret,
            regime_performance=regime_perf,
            signal_decay=signal_decay,
            feature_importance=feature_importance,
            drift_flags=drift,
            calibration_score=calibration_score,
        )
