"""Daten-Modul: Tages- und Wochendaten laden, cachen und auf Qualität prüfen.

Quelle ist yfinance, als Ersatz Stooq. Geladen wird inkrementell: Der Cache
(eine CSV je Symbol) wird nur um die neuen Tage ergänzt. Jede Auffälligkeit wird als
``DataIssue`` zurückgegeben, damit der Aufrufer (Scanner, Backtest) sie per Telegram
melden oder den Wert überspringen kann. Das Modul platziert keine Orders.
"""
from __future__ import annotations

import datetime as dt
import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

import pandas as pd
import requests

logger = logging.getLogger(__name__)

OHLCV = ["Open", "High", "Low", "Close", "Volume"]
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"
# Number of days re-downloaded on every update, so late corrections of the source are picked up.
REFRESH_OVERLAP_DAYS = 7

Fetcher = Callable[[str, dt.date], pd.DataFrame]


@dataclass(frozen=True)
class DataIssue:
    symbol: str
    severity: str  # "error" = do not use the symbol, "warning" = use with care
    message: str


class DataError(RuntimeError):
    """Raised when no source delivers usable data for a symbol."""


def fetch_yahoo(symbol: str, start: dt.date) -> pd.DataFrame:
    import yfinance as yf

    end = dt.date.today() + dt.timedelta(days=1)
    df = yf.Ticker(symbol).history(start=start, end=end, interval="1d", auto_adjust=False)
    return _normalize(df)


def stooq_symbol(symbol: str) -> str:
    """Map a Yahoo symbol to Stooq: PG -> pg.us, SIE.DE -> sie.de."""
    base, _, suffix = symbol.partition(".")
    return f"{base.lower()}.{suffix.lower() or 'us'}"


def fetch_stooq(symbol: str, start: dt.date) -> pd.DataFrame:
    url = "https://stooq.com/q/d/l/"
    params = {
        "s": stooq_symbol(symbol),
        "i": "d",
        "d1": start.strftime("%Y%m%d"),
        "d2": (dt.date.today() + dt.timedelta(days=1)).strftime("%Y%m%d"),
    }
    resp = requests.get(url, params=params, timeout=20)
    resp.raise_for_status()
    if not resp.text.strip() or resp.text.lstrip().startswith("No data"):
        return pd.DataFrame(columns=OHLCV)
    df = pd.read_csv(io.StringIO(resp.text), parse_dates=["Date"], index_col="Date")
    return _normalize(df)


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Keep OHLCV only, naive date index, sorted, no rows with missing prices."""
    if df is None or df.empty:
        return pd.DataFrame(columns=OHLCV)
    out = df.copy()
    idx = pd.to_datetime(out.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    out.index = idx.normalize()
    out.index.name = "Date"
    if "Volume" not in out.columns:
        out["Volume"] = float("nan")
    out = out[OHLCV].sort_index()
    out = out[~out.index.duplicated(keep="last")]
    return out.dropna(subset=["Open", "High", "Low", "Close"])


def _bad_ohlc(df: pd.DataFrame) -> pd.Series:
    return (
        (df["High"] < df[["Open", "Close", "Low"]].max(axis=1))
        | (df["Low"] > df[["Open", "Close", "High"]].min(axis=1))
        | (df[["Open", "High", "Low", "Close"]] <= 0).any(axis=1)
    )


def validate(
    df: pd.DataFrame,
    symbol: str,
    today: Optional[dt.date] = None,
    max_stale_days: int = 5,
    min_bars: int = 250,
    max_gap_days: int = 7,
    max_daily_move: float = 0.4,
    max_zero_volume_share: float = 0.05,
) -> list[DataIssue]:
    """Check one price history. An empty list means the data looks clean."""
    today = today or dt.date.today()
    issues: list[DataIssue] = []
    if df.empty:
        return [DataIssue(symbol, "error", "keine Daten erhalten")]

    if len(df) < min_bars:
        issues.append(DataIssue(symbol, "error", f"nur {len(df)} Tageskerzen (Minimum {min_bars})"))

    stale = (today - df.index[-1].date()).days
    if stale > max_stale_days:
        issues.append(DataIssue(symbol, "error", f"letzte Kerze {df.index[-1].date()} ist {stale} Tage alt"))

    bad_ohlc = _bad_ohlc(df)
    if bad_ohlc.any():
        issues.append(DataIssue(symbol, "error", f"{int(bad_ohlc.sum())} Kerzen mit unmöglichen OHLC-Werten"))

    gaps = df.index.to_series().diff().dt.days.dropna()
    if (gaps > max_gap_days).any():
        worst = gaps.idxmax()
        issues.append(DataIssue(symbol, "warning", f"Lücke von {int(gaps.max())} Tagen vor {worst.date()}"))

    moves = df["Close"].pct_change().abs().dropna()
    if (moves > max_daily_move).any():
        day = moves.idxmax()
        issues.append(
            DataIssue(symbol, "warning", f"Tagesbewegung {moves.max():.0%} am {day.date()} (Split nicht bereinigt?)")
        )

    zero_share = float((df["Volume"].fillna(0) <= 0).mean())
    if zero_share > max_zero_volume_share:
        issues.append(DataIssue(symbol, "warning", f"{zero_share:.0%} der Kerzen ohne Volumen"))

    return issues


def _cache_path(symbol: str, cache_dir: Path) -> Path:
    safe = symbol.replace("/", "_").replace("^", "_idx_")
    return cache_dir / f"{safe}.csv"


def _read_cache(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=OHLCV)
    df = pd.read_csv(path, parse_dates=["Date"], index_col="Date")
    return _normalize(df)


def load_history(
    symbol: str,
    years: int = 12,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    fetchers: Sequence[Fetcher] = (fetch_yahoo, fetch_stooq),
    today: Optional[dt.date] = None,
) -> tuple[pd.DataFrame, list[DataIssue]]:
    """Return (daily OHLCV, issues). Raises DataError if no source works and the cache is empty."""
    today = today or dt.date.today()
    cache_dir = Path(cache_dir)
    path = _cache_path(symbol, cache_dir)
    cached = _read_cache(path)

    full_start = today - dt.timedelta(days=int(years * 365.25))
    if cached.empty:
        start = full_start
    else:
        start = max(full_start, cached.index[-1].date() - dt.timedelta(days=REFRESH_OVERLAP_DAYS))

    issues: list[DataIssue] = []
    fresh = pd.DataFrame(columns=OHLCV)
    errors: list[str] = []
    for fetch in fetchers:
        try:
            fresh = _normalize(fetch(symbol, start))
        except Exception as exc:  # network, parsing, missing package: try the next source
            errors.append(f"{fetch.__name__}: {exc}")
            continue
        if not fresh.empty:
            break
        errors.append(f"{fetch.__name__}: leere Antwort")

    if fresh.empty:
        if cached.empty:
            raise DataError(f"{symbol}: keine Quelle lieferte Daten ({'; '.join(errors)})")
        issues.append(DataIssue(symbol, "warning", f"Update fehlgeschlagen, nutze Cache ({'; '.join(errors)})"))
        merged = cached
    else:
        if errors:
            logger.info("%s: Erstquelle ausgefallen, Ersatz genutzt (%s)", symbol, "; ".join(errors))
        merged = fresh if cached.empty else pd.concat([cached[cached.index < fresh.index[0]], fresh])

    merged = merged[merged.index >= pd.Timestamp(full_start)]
    # a broken last bar is usually the source's still-running day: drop it instead of losing the symbol
    if not merged.empty and _bad_ohlc(merged.iloc[-1:]).any():
        merged = merged.iloc[:-1]
        issues.append(DataIssue(symbol, "warning", "letzte Kerze unvollständig geliefert, ignoriert"))
    cache_dir.mkdir(parents=True, exist_ok=True)
    merged.to_csv(path)
    issues.extend(validate(merged, symbol, today=today))
    return merged, issues


# Session close plus a buffer for the final auction and data delay, in the exchange's own time zone.
SESSION_CLOSE = {".DE": ("Europe/Berlin", dt.time(17, 45))}
DEFAULT_SESSION_CLOSE = ("America/New_York", dt.time(16, 15))


def drop_unfinished_bar(symbol: str, daily: pd.DataFrame, now: Optional[dt.datetime] = None) -> pd.DataFrame:
    """Remove today's bar while the exchange is still trading, so every run uses the last close."""
    from zoneinfo import ZoneInfo

    if daily.empty:
        return daily
    tz_name, close = next((v for k, v in SESSION_CLOSE.items() if symbol.endswith(k)), DEFAULT_SESSION_CLOSE)
    local = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo(tz_name))
    if daily.index[-1].date() == local.date() and local.time() < close:
        return daily.iloc[:-1]
    return daily


def to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    """Weekly bars ending on Friday (label = week end). The running week is included."""
    if daily.empty:
        return daily
    agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    return daily.resample("W-FRI").agg(agg).dropna(subset=["Open", "High", "Low", "Close"])


def load_universe(symbols: Sequence[str], **kwargs) -> tuple[dict[str, pd.DataFrame], list[DataIssue]]:
    """Load many symbols. Symbols with an error-level issue are left out of the result."""
    data: dict[str, pd.DataFrame] = {}
    issues: list[DataIssue] = []
    for symbol in symbols:
        try:
            df, sym_issues = load_history(symbol, **kwargs)
        except DataError as exc:
            issues.append(DataIssue(symbol, "error", str(exc)))
            continue
        issues.extend(sym_issues)
        if not any(i.severity == "error" for i in sym_issues):
            data[symbol] = df
    return data, issues


def format_issues(issues: Sequence[DataIssue]) -> str:
    """Compact text for a Telegram message; empty string if there is nothing to report."""
    if not issues:
        return ""
    lines = [f"{'⛔' if i.severity == 'error' else '⚠️'} {i.symbol}: {i.message}" for i in issues]
    return "Datenprobleme:\n" + "\n".join(lines)
