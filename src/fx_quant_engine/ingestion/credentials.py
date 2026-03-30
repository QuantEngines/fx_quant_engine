from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class APICredentials:
    values: dict[str, str]

    def get(self, key: str, default: str | None = None) -> str | None:
        return self.values.get(key, default)


def load_credentials(prefix: str, required: list[str], optional: list[str] | None = None) -> APICredentials:
    optional = optional or []
    payload: dict[str, str] = {}

    missing: list[str] = []
    for key in required:
        env_key = f"{prefix}_{key}"
        value = os.getenv(env_key)
        if not value:
            missing.append(env_key)
            continue
        payload[key.lower()] = value

    for key in optional:
        env_key = f"{prefix}_{key}"
        value = os.getenv(env_key)
        if value:
            payload[key.lower()] = value

    if missing:
        raise RuntimeError(f"Missing required credentials: {', '.join(missing)}")
    return APICredentials(values=payload)
