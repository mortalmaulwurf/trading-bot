"""Stündliche und 4-Stunden-Kerzen für die Detailansicht. Nur abgeschlossene Kerzen, keine Signale."""

import datetime as dt
from threading import Lock

import pandas as pd

from src.data_fetcher import fetch_intraday

LOOKBACK_DAYS = 60
TTL = dt.timedelta(minutes=15)
STEPS = {"1h": pd.Timedelta(hours=1), "4h": pd.Timedelta(hours=4)}
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

_cache: dict[tuple[str, str], tuple[dt.datetime, list]] = {}
_lock = Lock()


def finished(frame: pd.DataFrame, now: dt.datetime, step: pd.Timedelta) -> pd.DataFrame:
    """Nur Kerzen, deren Zeitraum vorbei ist. Die laufende Kerze bleibt außen vor."""
    index = frame.index
    index = index.tz_convert("UTC") if index.tz else index.tz_localize("UTC")
    return frame[(index + step) <= pd.Timestamp(now)]


def rows(frame: pd.DataFrame) -> list:
    """Format wie bei Tageskerzen: Zeitstempel, OHLC, Volumen, Platzhalter für Signale."""
    return [
        [ts.isoformat(timespec="minutes"), *map(float, values), None, False]
        for ts, values in zip(frame.index, frame[COLUMNS].to_numpy())
    ]


def resample_to_4h(hourly: pd.DataFrame) -> pd.DataFrame:
    """Vierstundenfenster je Börsentag ab der ersten Stundenkerze, auch bei Zeitumstellung."""
    if hourly.empty:
        return hourly
    starts = hourly.index.to_series().groupby(hourly.index.date).transform("min")
    windows = starts + (hourly.index - starts).dt.floor("4h")
    return hourly.groupby(windows).agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    )


def bars(symbol: str, tf: str, now: dt.datetime | None = None) -> list:
    """Kerzen für 1h oder 4h. 4h entsteht erst aus abgeschlossenen 1h-Kerzen."""
    now = now or dt.datetime.now(dt.UTC)
    key = (symbol, tf)
    with _lock:
        cached = _cache.get(key)
    if cached and now - cached[0] < TTL:
        return cached[1]

    raw = fetch_intraday(symbol, "1h", LOOKBACK_DAYS)
    if raw.empty:
        return []
    hourly = finished(raw.sort_index(), now, STEPS["1h"])
    if hourly.empty:
        return []
    four = finished(resample_to_4h(hourly), now, STEPS["4h"])
    results = {"1h": rows(hourly), "4h": rows(four)}
    with _lock:
        for interval, candles in results.items():
            if candles:
                _cache[symbol, interval] = (now, candles)
    return results[tf]
