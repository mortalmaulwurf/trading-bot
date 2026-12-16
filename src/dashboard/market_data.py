"""Market data for the dashboard: Yahoo Finance via the scanner's data_fetcher, with a CSV cache.

If a download fails, the stale cache is used and the problem is reported, so one broken ticker
never empties the dashboard.
"""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from ..config import REPO_ROOT
from ..data_fetcher import fetch_daily

logger = logging.getLogger(__name__)

CACHE_DIR = REPO_ROOT / "data" / "cache"
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]
HISTORY_DAYS = 5 * 365 + 30   # ~260 weekly bars, enough for the 120-bar profile plus trend checks


@dataclass
class FetchResult:
    frames: dict[str, pd.DataFrame]
    errors: dict[str, str]
    stale: list[str]


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Timezone-naive date index, OHLCV columns only, sorted, no NaN rows."""
    out = df[COLUMNS].copy()
    out.index = pd.DatetimeIndex(pd.to_datetime(out.index)).tz_localize(None).normalize()
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out.dropna(subset=["Open", "High", "Low", "Close"])


def _cache_path(symbol: str, cache_dir: Path) -> Path:
    return cache_dir / (symbol.replace("/", "_").replace("^", "_") + ".csv")


def fetch_all(
    symbols: list[str],
    cache_dir: Path = CACHE_DIR,
    max_age_hours: float = 6.0,
    download: Callable[[str, int], pd.DataFrame] = fetch_daily,
    now: Optional[dt.datetime] = None,
) -> FetchResult:
    now = now or dt.datetime.now(dt.timezone.utc)
    cache_dir.mkdir(parents=True, exist_ok=True)
    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, str] = {}
    stale: list[str] = []
    for symbol in symbols:
        path = _cache_path(symbol, cache_dir)
        cached = None
        if path.exists():
            cached = pd.read_csv(path, index_col=0, parse_dates=True)
            age_h = (now.timestamp() - path.stat().st_mtime) / 3600
            if age_h <= max_age_hours and not cached.empty:
                frames[symbol] = normalize(cached)
                continue
        try:
            fresh = normalize(download(symbol, HISTORY_DAYS))
            fresh.to_csv(path)
            frames[symbol] = fresh
        except Exception as exc:  # network, unknown symbol, empty answer
            errors[symbol] = str(exc)[:200]
            logger.warning("Download failed for %s: %s", symbol, exc)
            if cached is not None and not cached.empty:
                frames[symbol] = normalize(cached)
                stale.append(symbol)
    return FetchResult(frames, errors, stale)


def drop_unfinished_bar(df: pd.DataFrame, now: Optional[dt.datetime] = None, close_hour_utc: int = 22) -> pd.DataFrame:
    """Removes today's daily bar while the day is still running (before close_hour_utc).
    22:00 UTC is after the US close; Xetra closes earlier, so DE stocks show up a few hours late, not wrong."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if len(df) and df.index[-1].date() == now.date() and now.hour < close_hour_utc:
        return df.iloc[:-1]
    return df


def to_weekly(daily: pd.DataFrame, now: Optional[dt.datetime] = None) -> pd.DataFrame:
    """Weekly bars (week ends Friday). A week that is not finished yet is dropped."""
    now = now or dt.datetime.now(dt.timezone.utc)
    agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    weekly = daily.resample("W-FRI").agg(agg).dropna(subset=["Open", "High", "Low", "Close"])
    if len(weekly) and weekly.index[-1].date() > now.date():
        weekly = weekly.iloc[:-1]
    elif len(weekly) and weekly.index[-1].date() == now.date() and now.hour < 22:
        weekly = weekly.iloc[:-1]
    return weekly
