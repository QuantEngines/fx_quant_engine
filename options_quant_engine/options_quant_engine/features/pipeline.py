from __future__ import annotations

from typing import Any

import pandas as pd

from options_quant_engine.features.base import registry
from options_quant_engine.features.builtins import register_builtin_features


class FeaturePipeline:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        if not registry.names():
            register_builtin_features()

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        feature_cfg = self.config.get("features", {})
        out = pd.DataFrame(index=df.index)
        for feature_name, enabled in feature_cfg.items():
            if not enabled:
                continue
            if feature_name not in registry.names():
                continue
            out[feature_name] = registry.get(feature_name)(df, self.config)
        return out.fillna(0.0)
