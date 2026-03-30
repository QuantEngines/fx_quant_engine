from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from fx_quant_engine.ingestion.base import BaseDataAdapter
from fx_quant_engine.schemas import DataFetchResult, SourceUsageRecord
from fx_quant_engine.utils.logging import get_logger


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

        cb_cfg = config.get("circuit_breaker", {})
        self.failure_threshold = int(cb_cfg.get("failure_threshold", 3))
        self.cooldown_seconds = int(cb_cfg.get("cooldown_seconds", 120))
        self.source_state: dict[str, dict[str, Any]] = {
            name: {"failures": 0, "open_until": None} for name in adapters
        }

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

    def _source_available(self, source: str, now: datetime) -> bool:
        state = self.source_state.get(source, {"open_until": None})
        open_until = state.get("open_until")
        if open_until is None:
            return True
        if now >= open_until:
            state["open_until"] = None
            state["failures"] = 0
            self.source_state[source] = state
            return True
        return False

    def _register_success(self, source: str) -> None:
        state = self.source_state.get(source, {"failures": 0, "open_until": None})
        state["failures"] = 0
        state["open_until"] = None
        self.source_state[source] = state

    def _register_failure(self, source: str, now: datetime) -> None:
        state = self.source_state.get(source, {"failures": 0, "open_until": None})
        state["failures"] = int(state.get("failures", 0)) + 1
        if state["failures"] >= self.failure_threshold:
            state["open_until"] = now + timedelta(seconds=self.cooldown_seconds)
            self.logger.warning(
                "Opening circuit for source=%s until %s after %s failures",
                source,
                state["open_until"].isoformat(),
                state["failures"],
            )
        self.source_state[source] = state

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
        now = datetime.now(timezone.utc)

        for source in candidates:
            if not self._is_enabled(source):
                continue
            if not self._source_available(source, now):
                self.logger.info("Skipping source=%s due to cooldown window", source)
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

                self._register_success(source)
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
                self._register_failure(source, now)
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
