from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config file must contain a mapping: {path}")
    return data


def load_all_configs(config_dir: str | Path) -> dict[str, dict[str, Any]]:
    cfg_dir = Path(config_dir)
    return {
        "universe": load_yaml(cfg_dir / "universe.yaml"),
        "data_sources": load_yaml(cfg_dir / "data_sources.yaml"),
        "features": load_yaml(cfg_dir / "features.yaml"),
        "regimes": load_yaml(cfg_dir / "regimes.yaml"),
        "models": load_yaml(cfg_dir / "models.yaml"),
        "risk": load_yaml(cfg_dir / "risk.yaml"),
        "output": load_yaml(cfg_dir / "output.yaml"),
    }
