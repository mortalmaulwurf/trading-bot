"""Point-in-time features of each Weinstein signal, written next to the journal for later evaluation.

Why: the paper tracking records only price, stop and result. Questions like "does the breakout work better when the
S&P 500 itself is in stage 2?" need the market state at the signal week. All features here are pure functions of price
data up to the signal week (causal rolling windows, no look-ahead), so they can also be backfilled for older signals.

Nothing in this module changes a signal, a stop or an exit. The hypotheses to test later are fixed BEFORE the sample
is evaluated (max. three): market stage 2, market breadth, relative strength.

Output: data/weinstein_features.csv (semicolon, decimal comma like the journal), key = (date, symbol).
Read for analysis: load_feature_table().
"""
from __future__ import annotations

import csv
import logging
import math
from collections import Counter
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from .capital_check import RISK_EUR, fx_for
from .weekly_scan import mansfield_rs
from .weinstein_backtest import BREAKOUT_WEEKS, SLOPE_WEEKS, SMA_WEEKS, STOP_WEEKS, VOLUME_WEEKS

logger = logging.getLogger(__name__)

MARKET_SYMBOL = "SPY"
STRATEGY = "weinstein"
FEATURE_PATH = Path(__file__).resolve().parent.parent / "data" / "weinstein_features.csv"
MARKET_PATH = Path(__file__).resolve().parent.parent / "data" / "weinstein_market.csv"
MARKET_COLUMNS = ["date", "spy_stage2", "spy_slope_pct", "breadth_pct", "breadth_n", "stage2_n", "signals_week"]
HISTORY_WEEKS = 104
DELIMITER = ";"


@dataclass(frozen=True)
class MarketState:
    date: str
    spy_close: float
    spy_sma30: float
    spy_slope_pct: float      # change of the 30-week average over SLOPE_WEEKS, in %
    spy_stage2: bool          # same trend condition as the Weinstein entry: close > average and average rising
    breadth_pct: float        # share of the universe meeting that trend condition, in %
    breadth_n: int            # number of symbols with enough history
    signals_week: int         # Weinstein signals in that week (journal)


@dataclass(frozen=True)
class SignalFeatures:
    date: str
    symbol: str
    spy_stage2: int           # 1 / 0
    spy_slope_pct: float
    breadth_pct: float
    signals_week: int
    mansfield_rs: Optional[float]   # ratio to the benchmark vs its own 52-week average, > 0 = stronger than the market
    stop_pct: float           # distance close -> stop in % of the close
    high_age_weeks: int       # weeks since the 26-week high was set (1 = the week before; larger = longer base)
    volume_x: float           # breakout-week volume / average of the previous VOLUME_WEEKS weeks
    sector: str = ""          # today's GICS sector from the index snapshot ("" if unknown); not price-derived
    sector_signals_week: int = 0   # signals of the same sector in the same week (0 = sector unknown)
    shares: int = 0           # whole shares at RISK_EUR risk (0 = not tradable with the account rules)
    fee_r: Optional[float] = None   # round-trip order fees in R at that size (empty if shares == 0)


FEATURE_COLUMNS = [f.name for f in fields(SignalFeatures)]
ORDER_FEE_EUR = 1.0       # broker fee per order; a round trip is two orders


def tradability(symbol: str, close: float, stop: float) -> tuple[int, Optional[float]]:
    """Whole shares at RISK_EUR risk and the round-trip fees in R at that size (fixed fees hurt small positions)."""
    per_share = (close - stop) / fx_for(symbol)
    shares = int(math.floor(RISK_EUR / per_share)) if per_share > 0 else 0
    if shares < 1:
        return 0, None
    return shares, round(2 * ORDER_FEE_EUR / (shares * per_share), 3)


def stage2_series(w: pd.DataFrame) -> pd.Series:
    """1.0 / 0.0 per week for the trend condition of the Weinstein entry, NaN while the history is too short."""
    close = w["Close"]
    sma = close.rolling(SMA_WEEKS).mean()
    prev = sma.shift(SLOPE_WEEKS)
    return ((close > sma) & (sma > prev)).astype(float).where(prev.notna())


def market_state(weekly: Mapping[str, pd.DataFrame], spy: pd.DataFrame, date: str, signals_week: int,
                 stage2: Optional[Mapping[str, pd.Series]] = None) -> Optional[MarketState]:
    """Market regime and breadth as known at the close of the given week."""
    ts = pd.Timestamp(date)
    if ts not in spy.index:
        return None
    close = spy["Close"]
    sma = close.rolling(SMA_WEEKS).mean()
    prev = sma.shift(SLOPE_WEEKS)
    if not np.isfinite(prev.loc[ts]):
        return None
    stage2 = stage2 if stage2 is not None else {s: stage2_series(w) for s, w in weekly.items()}
    flags = [float(v) for v in (s.get(ts, np.nan) for s in stage2.values()) if np.isfinite(v)]
    if not flags:
        return None
    return MarketState(
        date=date, spy_close=round(float(close.loc[ts]), 2), spy_sma30=round(float(sma.loc[ts]), 2),
        spy_slope_pct=round((float(sma.loc[ts]) / float(prev.loc[ts]) - 1) * 100, 2),
        spy_stage2=bool(close.loc[ts] > sma.loc[ts] and sma.loc[ts] > prev.loc[ts]),
        breadth_pct=round(100 * float(np.mean(flags)), 1), breadth_n=len(flags), signals_week=signals_week)


def signal_features(w: pd.DataFrame, spy: pd.DataFrame, symbol: str, date: str, market: MarketState,
                    sector: str = "", sector_signals_week: int = 0) -> Optional[SignalFeatures]:
    """Features of one signal from data up to and including the signal week."""
    ts = pd.Timestamp(date)
    if ts not in w.index:
        return None
    w, spy_cut = w[w.index <= ts], spy[spy.index <= ts]
    i = len(w) - 1
    if i < SMA_WEEKS + BREAKOUT_WEEKS or i < VOLUME_WEEKS:
        return None
    close = float(w["Close"].iloc[-1])
    stop = float(w["Low"].iloc[-STOP_WEEKS:].min())
    prior_high = w["High"].iloc[i - BREAKOUT_WEEKS:i].to_numpy()
    age = int(np.argmax(prior_high[::-1])) + 1          # latest occurrence of the 26-week high, 1 = previous week
    vol_avg = float(w["Volume"].iloc[i - VOLUME_WEEKS:i].mean())
    rs = mansfield_rs(w, spy_cut)
    shares, fee_r = tradability(symbol, close, stop)
    return SignalFeatures(
        date=date, symbol=symbol, spy_stage2=int(market.spy_stage2), spy_slope_pct=market.spy_slope_pct,
        breadth_pct=market.breadth_pct, signals_week=market.signals_week,
        mansfield_rs=None if rs is None else round(rs, 4),
        stop_pct=round((close - stop) / close * 100, 2), high_age_weeks=age,
        volume_x=round(float(w["Volume"].iloc[-1]) / vol_avg, 2) if vol_avg > 0 else 0.0,
        sector=sector, sector_signals_week=sector_signals_week if sector else 0, shares=shares, fee_r=fee_r)


def build_features(pairs: Sequence[tuple[str, str]], weekly: Mapping[str, pd.DataFrame], spy: pd.DataFrame,
                   sectors: Optional[Mapping[str, str]] = None) -> list[SignalFeatures]:
    """Features for (date, symbol) pairs; pairs without enough data are skipped."""
    sectors = sectors or {}
    stage2 = {s: stage2_series(w) for s, w in weekly.items()}
    per_date: dict[str, int] = {}
    per_sector: dict[tuple[str, str], int] = {}
    for date, symbol in pairs:
        per_date[date] = per_date.get(date, 0) + 1
        if sectors.get(symbol):
            per_sector[(date, sectors[symbol])] = per_sector.get((date, sectors[symbol]), 0) + 1
    markets = {d: market_state(weekly, spy, d, n, stage2) for d, n in per_date.items()}
    out: list[SignalFeatures] = []
    for date, symbol in pairs:
        market = markets[date]
        if market is None or symbol not in weekly:
            logger.warning("Keine Merkmale für %s %s (Daten fehlen)", symbol, date)
            continue
        sector = sectors.get(symbol) or ""
        feat = signal_features(weekly[symbol], spy, symbol, date, market, sector, per_sector.get((date, sector), 0))
        if feat is not None:
            out.append(feat)
    return out


# --- CSV (same conventions as the journal: semicolon, decimal comma) ---

def _cell(v: object) -> str:
    if v is None:
        return ""
    return str(v).replace(".", ",") if isinstance(v, float) else str(v)


def read_features(path: Path = FEATURE_PATH) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=DELIMITER))


def _migrate_header(path: Path) -> None:
    """Rewrite a file written with an older column set (new columns stay empty for old rows)."""
    if not path.exists() or path.stat().st_size == 0:
        return
    with open(path, newline="", encoding="utf-8-sig") as f:
        header = f.readline().strip().split(DELIMITER)
    if header == FEATURE_COLUMNS:
        return
    rows = read_features(path)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FEATURE_COLUMNS, delimiter=DELIMITER, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def append_features(feats: Sequence[SignalFeatures], path: Path = FEATURE_PATH) -> int:
    """Append features for new (date, symbol) keys; existing rows stay untouched."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _migrate_header(path)
    existing = {(r["date"], r["symbol"]) for r in read_features(path)}
    new = [f for f in feats if (f.date, f.symbol) not in existing]
    write_header = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8-sig" if write_header else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FEATURE_COLUMNS, delimiter=DELIMITER)
        if write_header:
            w.writeheader()
        for feat in new:
            w.writerow({k: _cell(v) for k, v in asdict(feat).items()})
    return len(new)


def _rewrite(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FEATURE_COLUMNS, delimiter=DELIMITER, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def fill_missing_sectors(sectors: Mapping[str, str], path: Path = FEATURE_PATH) -> int:
    """Set the sector of old rows that were written while no index list was available.

    Returns the number of rows filled. The per-week sector count is recalculated from the rows of the file.
    """
    rows = read_features(path)
    filled = [r for r in rows if not r.get("sector") and sectors.get(r["symbol"])]
    if not filled:
        return 0
    for r in filled:
        r["sector"] = sectors[r["symbol"]]
    counts = Counter((r["date"], r["sector"]) for r in rows if r.get("sector"))
    for r in filled:
        r["sector_signals_week"] = str(counts[(r["date"], r["sector"])])
    _rewrite(path, rows)
    return len(filled)


def fill_missing_tradability(journal_rows: Sequence[Mapping[str, str]], path: Path = FEATURE_PATH) -> int:
    """Add shares and fee_r to old rows (written before these columns existed), using close and stop from the journal."""
    prices = {(r["date"], r["symbol"]): (float(str(r["close"]).replace(",", ".")), float(str(r["stop"]).replace(",", ".")))
              for r in journal_rows if r.get("strategy") == STRATEGY and r.get("close") and r.get("stop")}
    rows = read_features(path)
    todo = [r for r in rows if r.get("shares", "") == "" and (r["date"], r["symbol"]) in prices]
    for r in todo:
        shares, fee_r = tradability(r["symbol"], *prices[(r["date"], r["symbol"])])
        r["shares"], r["fee_r"] = str(shares), _cell(fee_r)
    if todo:
        _rewrite(path, rows)
    return len(todo)


def load_feature_table(path: Path = FEATURE_PATH) -> pd.DataFrame:
    """Features as a DataFrame for analysis (numbers parsed)."""
    return pd.read_csv(path, sep=DELIMITER, decimal=",", encoding="utf-8-sig")


def update_features(weekly: Mapping[str, pd.DataFrame], spy: pd.DataFrame, journal_rows: Sequence[Mapping[str, str]],
                    path: Path = FEATURE_PATH, sectors: Optional[Mapping[str, str]] = None) -> tuple[Optional[MarketState], int]:
    """Add features for every journaled Weinstein signal that has none yet (new signals and backfill).

    Returns the market state of the latest completed week (for the Telegram message) and the number of new rows.
    """
    rows = [r for r in journal_rows if r.get("strategy") == STRATEGY]
    have = {(r["date"], r["symbol"]) for r in read_features(path)}
    pairs = sorted({(r["date"], r["symbol"]) for r in rows} - have)
    added = append_features(build_features(pairs, weekly, spy, sectors), path) if pairs else 0
    if sectors:
        fill_missing_sectors(sectors, path)
    fill_missing_tradability(rows, path)
    latest = f"{spy.index[-1]:%Y-%m-%d}"
    current = market_state(weekly, spy, latest, sum(1 for r in rows if r["date"] == latest))
    return current, added


def market_history(weekly: Mapping[str, pd.DataFrame], spy: pd.DataFrame, journal_rows: Sequence[Mapping[str, str]],
                   weeks: int = HISTORY_WEEKS) -> list[MarketState]:
    """Market state for each of the last `weeks` completed weeks (causal, so it can be rebuilt at any time)."""
    stage2 = {s: stage2_series(w) for s, w in weekly.items()}
    counts = Counter(r["date"] for r in journal_rows if r.get("strategy") == STRATEGY)
    out: list[MarketState] = []
    for ts in spy.index[-weeks:]:
        date = f"{ts:%Y-%m-%d}"
        state = market_state(weekly, spy, date, counts.get(date, 0), stage2)
        if state is not None:
            out.append(state)
    return out


def write_market_history(states: Sequence[MarketState], path: Path = MARKET_PATH) -> int:
    """Rewrite the weekly market table used by the dashboard (small file, always complete)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MARKET_COLUMNS, delimiter=DELIMITER)
        w.writeheader()
        for m in states:
            w.writerow({"date": m.date, "spy_stage2": int(m.spy_stage2), "spy_slope_pct": _cell(round(m.spy_slope_pct, 2)),
                        "breadth_pct": _cell(round(m.breadth_pct, 1)), "breadth_n": m.breadth_n,
                        "stage2_n": round(m.breadth_pct / 100 * m.breadth_n), "signals_week": m.signals_week})
    tmp.replace(path)
    return len(states)


def format_market_line(m: MarketState) -> str:
    trend = "ja" if m.spy_stage2 else "nein"
    return (f"Markt: S&P 500 in Phase 2: {trend} (30W-Linie {m.spy_slope_pct:+.1f} % in {SLOPE_WEEKS} Wochen) · "
            f"Breite: {m.breadth_pct:.0f} % der {m.breadth_n} Werte in Phase 2")
