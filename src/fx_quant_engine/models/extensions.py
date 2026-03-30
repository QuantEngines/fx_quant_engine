"""Placeholder for future model extensions.

This module is intentionally lightweight in the starter phase. Future additions can
include gradient boosting, probabilistic forecasts, and online learning modules.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ModelExtensionConfig:
    enabled: bool = False
    name: str = "baseline_extension"
