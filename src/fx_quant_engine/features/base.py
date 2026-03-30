from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pandas as pd

FeatureFn = Callable[[pd.DataFrame, dict[str, Any]], pd.Series]


class FeatureRegistry:
    def __init__(self) -> None:
        self._features: dict[str, FeatureFn] = {}

    def register(self, name: str, fn: FeatureFn) -> None:
        if name in self._features:
            raise ValueError(f"Feature already registered: {name}")
        self._features[name] = fn

    def get(self, name: str) -> FeatureFn:
        return self._features[name]

    def names(self) -> list[str]:
        return list(self._features.keys())


registry = FeatureRegistry()
