from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from options_quant_engine.ingestion.base import BaseDataAdapter
from options_quant_engine.schemas import DataFetchResult, SourceUsageRecord
from options_quant_engine.utils.logging import get_logger


class DataSourceRouter:
    def __init__(
        self,
        adapters: dict[str, BaseDataAdapter],
        config: dict[str, Any],
    ) -> None:
        self.adapters = adapters
        self.config = config
        self.logger = get_logger(self.__class__.__name__)
        self.usage_log: list[SourceUsageRecord] = []

    def _get_candidate_sources(self, asset: str) -> list[str]:
        source_cfg = self.config
        mapped = source_cfg.get("asset_source_map", {}).get(asset)
        if mapped:
            return mapped
        g10 = asset in {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF"}
        key = "g10" if g10 else "default"
        return source_cfg.get("source_priority", {}).get(key, ["mock"])

    def _is_enabled(self, source: str) -> bool:
        return bool(self.config.get("enabled_sources", {}).get(source, False))

    def _tag(self, source: str) -> tuple[str, int]:
        reliability = self.config.get("reliability_tags", {}).get(source, "low")
        latency_ms = int(self.config.get("latency_tags_ms", {}).get(source, 1000))
        return reliability, latency_ms

    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> DataFetchResult:
        return self._fetch_with_fallback("price", asset, start, end)

    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> DataFetchResult:
        return self._fetch_with_fallback("macro", key, start, end)

    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> DataFetchResult:
        return self._fetch_with_fallback("rate", asset, start, end)

    def _fetch_with_fallback(
        self,
        usage_type: str,
        key: str,
        start: datetime,
        end: datetime,
    ) -> DataFetchResult:
        candidates = self._get_candidate_sources(key)
        last_err = "No source attempted"

        for source in candidates:
            if not self._is_enabled(source):
                continue
            adapter = self.adapters.get(source)
            if adapter is None:
                continue
            try:
                if usage_type == "price":
                    data = adapter.fetch_price_data(key, start, end)
                elif usage_type == "macro":
                    data = adapter.fetch_macro_data(key, start, end)
                else:
                    data = adapter.fetch_rate_data(key, start, end)
                reliability, latency_ms = self._tag(source)
                self.usage_log.append(SourceUsageRecord(asset=key, source=source, usage_type=usage_type))
                self.logger.info("Fetched %s data for %s via %s", usage_type, key, source)
                return DataFetchResult(
                    data=data,
                    source=source,
                    reliability=reliability,
                    latency_ms=latency_ms,
                )
            except Exception as exc:  # noqa: BLE001
                last_err = str(exc)
                self.usage_log.append(
                    SourceUsageRecord(
                        asset=key,
                        source=source,
                        usage_type=usage_type,
                        success=False,
                        error=last_err,
                    )
                )
                self.logger.warning(
                    "Failed %s data fetch for %s via %s: %s",
                    usage_type,
                    key,
                    source,
                    last_err,
                )

        return DataFetchResult(
            data=pd.DataFrame(),
            source="none",
            reliability="low",
            latency_ms=9999,
            success=False,
            error=last_err,
        )
