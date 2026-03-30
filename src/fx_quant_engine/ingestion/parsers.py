from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd


class BaseResponseParser:
    def parse_price(self, payload: dict[str, Any], start: datetime, end: datetime) -> pd.DataFrame:
        return _extract_price(payload, start, end)

    def parse_macro(self, payload: dict[str, Any], key: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _extract_series(payload, key, start, end)

    def parse_rate(self, payload: dict[str, Any], column: str, start: datetime, end: datetime) -> pd.DataFrame:
        return _extract_series(payload, column, start, end)


class BreezeResponseParser(BaseResponseParser):
    pass


class ZerodhaResponseParser(BaseResponseParser):
    pass


class NSEResponseParser(BaseResponseParser):
    pass


class RBIResponseParser(BaseResponseParser):
    pass


def _extract_price(payload: dict[str, Any], start: datetime, end: datetime) -> pd.DataFrame:
    records = payload.get("data")
    if not isinstance(records, list) or not records:
        raise RuntimeError("Invalid payload: 'data' must be a non-empty list")

    df = pd.DataFrame(records)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        df = df.dropna(subset=["timestamp"]).set_index("timestamp")
    elif "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
        df = df.dropna(subset=["date"]).set_index("date")
    else:
        raise RuntimeError("Invalid payload: missing timestamp/date column")

    if "close" not in df.columns:
        if "price" in df.columns:
            df = df.rename(columns={"price": "close"})
        else:
            raise RuntimeError("Invalid payload: missing close/price column")

    out = df[["close"]].sort_index()
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    start_ts = start_ts.tz_localize("UTC") if start_ts.tzinfo is None else start_ts.tz_convert("UTC")
    end_ts = end_ts.tz_localize("UTC") if end_ts.tzinfo is None else end_ts.tz_convert("UTC")
    clipped = out[(out.index >= start_ts) & (out.index <= end_ts)]
    if clipped.empty:
        raise RuntimeError("Invalid payload: no records in requested window")
    return clipped


def _extract_series(payload: dict[str, Any], key: str, start: datetime, end: datetime) -> pd.DataFrame:
    records = payload.get("data")
    if not isinstance(records, list) or not records:
        raise RuntimeError("Invalid payload: 'data' must be a non-empty list")

    df = pd.DataFrame(records)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
        df = df.dropna(subset=["timestamp"]).set_index("timestamp")
    elif "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
        df = df.dropna(subset=["date"]).set_index("date")
    else:
        raise RuntimeError("Invalid payload: missing timestamp/date column")

    if key not in df.columns:
        raise RuntimeError(f"Invalid payload: missing required column '{key}'")

    out = df[[key]].sort_index()
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    start_ts = start_ts.tz_localize("UTC") if start_ts.tzinfo is None else start_ts.tz_convert("UTC")
    end_ts = end_ts.tz_localize("UTC") if end_ts.tzinfo is None else end_ts.tz_convert("UTC")
    clipped = out[(out.index >= start_ts) & (out.index <= end_ts)]
    if clipped.empty:
        raise RuntimeError("Invalid payload: no records in requested window")
    return clipped
