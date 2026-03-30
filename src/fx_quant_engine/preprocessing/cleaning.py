from __future__ import annotations

import pandas as pd


def preprocess_market_data(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy().sort_index()
    out = out[~out.index.duplicated(keep="last")]
    out = out.ffill().dropna(how="all")
    return out
