from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import os
from typing import Any

import numpy as np
import pandas as pd

from options_quant_engine.ingestion.base import BaseDataAdapter
from options_quant_engine.ingestion.credentials import APICredentials, load_credentials
from options_quant_engine.ingestion.http_client import HttpClient, RetryConfig


def _mock_price_series(asset: str, start: datetime, end: datetime, seed: int) -> pd.DataFrame:
    idx = pd.date_range(start=start, end=end, freq="B")
    rng = np.random.default_rng(seed)
    steps = rng.normal(loc=0.0, scale=0.002, size=len(idx))
    base = 80.0 if asset.endswith("INR") else 1.1
    px = base * np.exp(np.cumsum(steps))
    return pd.DataFrame({"close": px}, index=idx)


def _mock_macro_series(key: str, start: datetime, end: datetime, seed: int) -> pd.DataFrame:
    idx = pd.date_range(start=start, end=end, freq="B")
    rng = np.random.default_rng(seed)
    values = rng.normal(loc=0.0, scale=1.0, size=len(idx))
    return pd.DataFrame({key: values}, index=idx)


def _mock_rate_series(asset: str, start: datetime, end: datetime, seed: int) -> pd.DataFrame:
    idx = pd.date_range(start=start, end=end, freq="B")
    rng = np.random.default_rng(seed)
    rate = 0.05 + rng.normal(loc=0.0, scale=0.002, size=len(idx))
    return pd.DataFrame({f"{asset}_rate": rate}, index=idx)


def _retry_config_from_env() -> RetryConfig:
    return RetryConfig(
        timeout_sec=float(os.getenv("OQE_HTTP_TIMEOUT_SEC", "5.0")),
        max_attempts=int(os.getenv("OQE_HTTP_MAX_ATTEMPTS", "3")),
        backoff_sec=float(os.getenv("OQE_HTTP_BACKOFF_SEC", "0.5")),
    )


def _to_price_frame(payload: dict[str, Any], start: datetime, end: datetime) -> pd.DataFrame:
    records = payload.get("data", [])
    if not isinstance(records, list) or not records:
        raise RuntimeError("Price payload missing 'data' list")
    df = pd.DataFrame(records)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        df = df.dropna(subset=["timestamp"]).set_index("timestamp")
    elif "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
        df = df.dropna(subset=["date"]).set_index("date")
    else:
        idx = pd.date_range(start=start, end=end, periods=len(df), tz="UTC")
        df.index = idx
    if "close" not in df.columns:
        if "price" in df.columns:
            df = df.rename(columns={"price": "close"})
        else:
            raise RuntimeError("Price payload missing close/price column")
    return df[["close"]].sort_index()


def _to_series_frame(payload: dict[str, Any], key: str, start: datetime, end: datetime) -> pd.DataFrame:
    records = payload.get("data", [])
    if not isinstance(records, list) or not records:
        raise RuntimeError("Series payload missing 'data' list")
    df = pd.DataFrame(records)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        df = df.dropna(subset=["timestamp"]).set_index("timestamp")
    elif "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
        df = df.dropna(subset=["date"]).set_index("date")
    else:
        idx = pd.date_range(start=start, end=end, periods=len(df), tz="UTC")
        df.index = idx
    if key not in df.columns:
        # Accept first numeric column as a tolerant API stub fallback.
        numeric = df.select_dtypes(include="number")
        if numeric.empty:
            raise RuntimeError(f"Series payload missing '{key}'")
        return numeric.iloc[:, :1].rename(columns={numeric.columns[0]: key})
    return df[[key]].sort_index()


def _live_enabled(env_key: str) -> bool:
    return os.getenv(env_key, "false").lower() in {"1", "true", "yes", "on"}


@dataclass
class BreezeAdapter(BaseDataAdapter):
    use_live: bool = False
    base_url: str | None = None

    def __post_init__(self) -> None:
        self.use_live = self.use_live or _live_enabled("BREEZE_LIVE_ENABLED")
        self.base_url = self.base_url or os.getenv("BREEZE_BASE_URL")
        self.client = HttpClient(_retry_config_from_env())

    def _creds(self) -> APICredentials:
        return load_credentials("BREEZE", required=["API_KEY", "API_SECRET"], optional=["SESSION_TOKEN"])

    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            if not self.base_url:
                raise RuntimeError("Breeze live enabled but BREEZE_BASE_URL not configured")
            creds = self._creds()
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/v1/price",
                params={"symbol": asset, "start": start.isoformat(), "end": end.isoformat()},
                headers={"X-API-KEY": creds.get("api_key", "")},
            )
            return _to_price_frame(payload, start, end)
        return _mock_price_series(asset, start, end, seed=1)

    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            if not self.base_url:
                raise RuntimeError("Breeze live enabled but BREEZE_BASE_URL not configured")
            creds = self._creds()
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/v1/macro",
                params={"key": key, "start": start.isoformat(), "end": end.isoformat()},
                headers={"X-API-KEY": creds.get("api_key", "")},
            )
            return _to_series_frame(payload, key, start, end)
        return _mock_macro_series(key, start, end, seed=2)

    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            if not self.base_url:
                raise RuntimeError("Breeze live enabled but BREEZE_BASE_URL not configured")
            creds = self._creds()
            col = f"{asset}_rate"
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/v1/rates",
                params={"symbol": asset, "start": start.isoformat(), "end": end.isoformat()},
                headers={"X-API-KEY": creds.get("api_key", "")},
            )
            return _to_series_frame(payload, col, start, end)
        return _mock_rate_series(asset, start, end, seed=3)

    def health_check(self) -> bool:
        if not self.use_live:
            return True
        return bool(self.base_url)


@dataclass
class ZerodhaAdapter(BaseDataAdapter):
    use_live: bool = False
    base_url: str | None = None

    def __post_init__(self) -> None:
        self.use_live = self.use_live or _live_enabled("ZERODHA_LIVE_ENABLED")
        self.base_url = self.base_url or os.getenv("ZERODHA_BASE_URL")
        self.client = HttpClient(_retry_config_from_env())

    def _creds(self) -> APICredentials:
        return load_credentials("ZERODHA", required=["API_KEY", "ACCESS_TOKEN"])

    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            if not self.base_url:
                raise RuntimeError("Zerodha live enabled but ZERODHA_BASE_URL not configured")
            creds = self._creds()
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/instruments/historical",
                params={"symbol": asset, "start": start.isoformat(), "end": end.isoformat()},
                headers={
                    "X-Kite-Version": "3",
                    "Authorization": f"token {creds.get('api_key', '')}:{creds.get('access_token', '')}",
                },
            )
            return _to_price_frame(payload, start, end)
        return _mock_price_series(asset, start, end, seed=4)

    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        raise NotImplementedError("Zerodha macro data not supported")

    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        raise NotImplementedError("Zerodha rates not supported")

    def health_check(self) -> bool:
        if not self.use_live:
            return True
        return bool(self.base_url)


class NSEAdapter(BaseDataAdapter):
    def __init__(self, use_live: bool = False, base_url: str | None = None) -> None:
        self.use_live = use_live or _live_enabled("NSE_LIVE_ENABLED")
        self.base_url = base_url or os.getenv("NSE_BASE_URL", "https://www.nseindia.com")
        self.client = HttpClient(_retry_config_from_env())

    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/historical/foCPV",
                params={"symbol": asset, "from": start.strftime("%d-%m-%Y"), "to": end.strftime("%d-%m-%Y")},
                headers={"User-Agent": "options-quant-engine/0.1"},
            )
            return _to_price_frame(payload, start, end)
        return _mock_price_series(asset, start, end, seed=5)

    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/allIndices",
                headers={"User-Agent": "options-quant-engine/0.1"},
            )
            return _to_series_frame(payload, key, start, end)
        return _mock_macro_series(key, start, end, seed=6)

    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            col = f"{asset}_rate"
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/live-analysis-oi-spurts-underlyings",
                headers={"User-Agent": "options-quant-engine/0.1"},
            )
            return _to_series_frame(payload, col, start, end)
        return _mock_rate_series(asset, start, end, seed=7)

    def health_check(self) -> bool:
        return True


class RBIAdapter(BaseDataAdapter):
    def __init__(self, use_live: bool = False, base_url: str | None = None) -> None:
        self.use_live = use_live or _live_enabled("RBI_LIVE_ENABLED")
        self.base_url = base_url or os.getenv("RBI_BASE_URL", "https://data.rbi.org.in")
        self.client = HttpClient(_retry_config_from_env())

    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/exchange-rate",
                params={"pair": asset, "from": start.isoformat(), "to": end.isoformat()},
            )
            return _to_price_frame(payload, start, end)
        return _mock_price_series(asset, start, end, seed=8)

    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/macro",
                params={"series": key, "from": start.isoformat(), "to": end.isoformat()},
            )
            return _to_series_frame(payload, key, start, end)
        return _mock_macro_series(key, start, end, seed=9)

    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        if self.use_live:
            col = f"{asset}_rate"
            payload = self.client.get_json(
                f"{self.base_url.rstrip('/')}/api/policy-rates",
                params={"asset": asset, "from": start.isoformat(), "to": end.isoformat()},
            )
            return _to_series_frame(payload, col, start, end)
        return _mock_rate_series(asset, start, end, seed=10)

    def health_check(self) -> bool:
        return True


class FreeFXAdapter(BaseDataAdapter):
    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _mock_price_series(asset, start, end, seed=11)

    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _mock_macro_series(key, start, end, seed=12)

    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _mock_rate_series(asset, start, end, seed=13)

    def health_check(self) -> bool:
        return True


class MockAdapter(BaseDataAdapter):
    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _mock_price_series(asset, start, end, seed=42)

    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _mock_macro_series(key, start, end, seed=43)

    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _mock_rate_series(asset, start, end, seed=44)

    def health_check(self) -> bool:
        return True
