from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

import pandas as pd


class BaseDataAdapter(ABC):
    @abstractmethod
    def fetch_price_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        pass

    @abstractmethod
    def fetch_macro_data(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        pass

    @abstractmethod
    def fetch_rate_data(self, asset: str, start: datetime, end: datetime) -> pd.DataFrame:
        pass

    @abstractmethod
    def health_check(self) -> bool:
        pass
