"""Synthetic OHLCV data so the dashboard can be built and viewed without internet or Yahoo access.
The site marks such a build as DEMO; never use it for decisions."""
from __future__ import annotations

import zlib

import numpy as np
import pandas as pd


def synthetic_daily(symbol: str, n: int = 1300, end: str = "2026-12-15") -> pd.DataFrame:
    rng = np.random.default_rng(zlib.crc32(symbol.encode()))
    idx = pd.bdate_range(end=end, periods=n)
    drift = rng.normal(0.0003, 0.0004)
    cycle = np.sin(np.linspace(0, rng.uniform(6, 14), n)) * 0.0035
    rets = drift + cycle + rng.normal(0, 0.011, n)
    close = rng.uniform(40, 400) * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[close[0]], close[:-1]]) * (1 + rng.normal(0, 0.002, n))
    spread = np.abs(rng.normal(0.008, 0.004, n))
    high = np.maximum(open_, close) * (1 + spread)
    low = np.minimum(open_, close) * (1 - spread)
    volume = rng.uniform(0.6, 1.4, n) * rng.uniform(1e6, 2e7) * (1 + 2 * np.abs(rets) / 0.011)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume}, index=idx)
