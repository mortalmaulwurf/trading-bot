"""Weinstein breakout, paper tracking (real out-of-sample data, no money).

Every weekly run scans the large universe (S&P 500 list, cached in data/universe_big.json) for a new Weinstein
signal on the last completed weekly bar (rules and parameters exactly as in src/weinstein_backtest.py, not changed),
writes new signals to the journal (strategy "weinstein") and follows every journaled signal with the strategy's own
exit rules: entry at the next weekly open, stop = 10-week low, exit on a weekly close below the 30-week average.
Result per signal in R after 0.1 % costs per side. Judge it only with enough closed trades (>= 30).
Usage: python -m src.weinstein_paper   (./update.sh paper; also runs at the end of the Saturday scan)
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from . import backtest as bt
from . import dip_scan as dip
from . import market_data as md
from . import signal_features as sf
from . import universe_snapshot as us
from .capital_check import RISK_EUR, fx_for
from .config import get_telegram_credentials
from .notifier import send_telegram_message
from .weinstein_backtest import BREAKOUT_WEEKS, SMA_WEEKS, VOLUME_WEEKS, weinstein

logger = logging.getLogger(__name__)

STRATEGY = "weinstein"
MIN_BARS = SMA_WEEKS + BREAKOUT_WEEKS + 5
MIN_CLOSED_FOR_JUDGEMENT = 30


@dataclass(frozen=True)
class WSignal:
    date: str          # label of the signal week (Friday)
    symbol: str
    close: float
    breakout: float    # highest high of the previous 26 weeks
    stop: float        # lowest low of the last 10 weeks
    sma30: float
    volume_x: float    # breakout-week volume / average of the previous 10 weeks


@dataclass(frozen=True)
class Follow:
    status: str                  # "wartet" | "kein Einstieg" | "offen" | "geschlossen"
    entry: Optional[float] = None
    exit: Optional[float] = None
    r: Optional[float] = None    # closed: final R; open: R at the last weekly close


def find_signals(weekly: dict[str, pd.DataFrame]) -> list[WSignal]:
    """New signals on the last bar of each completed weekly series."""
    out: list[WSignal] = []
    for sym, w in weekly.items():
        if len(w) < MIN_BARS:
            continue
        sig = weinstein(w)
        stop = float(sig.stop.iloc[-1])
        if not bool(sig.entry.iloc[-1]) or not np.isfinite(stop):
            continue
        close = float(w["Close"].iloc[-1])
        vol_avg = float(w["Volume"].shift(1).rolling(VOLUME_WEEKS).mean().iloc[-1])
        out.append(WSignal(
            date=f"{w.index[-1]:%Y-%m-%d}", symbol=sym, close=round(close, 2),
            breakout=round(float(w["High"].shift(1).rolling(BREAKOUT_WEEKS).max().iloc[-1]), 2),
            stop=round(stop, 2), sma30=round(float(w["Close"].rolling(SMA_WEEKS).mean().iloc[-1]), 2),
            volume_x=round(float(w["Volume"].iloc[-1]) / vol_avg, 1) if vol_avg > 0 else 0.0))
    return sorted(out, key=lambda s: (-s.volume_x, s.symbol))


def follow(w: pd.DataFrame, date: str, stop: float, cost: float = bt.COST_PER_SIDE) -> Follow:
    """Simulate one journaled signal with the strategy's rules (each signal on its own, no position limit)."""
    ts = pd.Timestamp(date)
    if ts not in w.index:
        return Follow("wartet")
    i = w.index.get_loc(ts)
    if i + 1 >= len(w):
        return Follow("wartet")
    o, low, close = w["Open"].to_numpy(), w["Low"].to_numpy(), w["Close"].to_numpy()
    sma = w["Close"].rolling(SMA_WEEKS).mean().to_numpy()
    entry = float(o[i + 1])
    if entry <= stop:
        return Follow("kein Einstieg", entry)
    risk = entry - stop

    def r_at(px: float) -> float:
        return (px * (1 - cost) - entry * (1 + cost)) / risk

    for j in range(i + 1, len(w)):
        if j > i + 1 and close[j - 1] < sma[j - 1]:
            return Follow("geschlossen", entry, float(o[j]), r_at(float(o[j])))
        if o[j] <= stop:
            return Follow("geschlossen", entry, float(o[j]), r_at(float(o[j])))
        if low[j] <= stop:
            return Follow("geschlossen", entry, stop, r_at(stop))
    return Follow("offen", entry, None, r_at(float(close[-1])))


def journal_rows(signals: list[WSignal]) -> list[dip.DipCandidate]:
    """Signals in the journal's columns (zone = 26-week breakout level, target = exit line 30-week average)."""
    return [dip.DipCandidate(date=s.date, symbol=s.symbol, name=s.symbol, close=s.close, high20=s.breakout, dip_pct=0.0,
                             zone="26W-Ausbruch", zone_price=s.breakout, zone_dist_pct=round((s.breakout / s.close - 1) * 100, 1),
                             stop=s.stop, target_name="Ausstieg 30W-Linie", target=s.sma30, crv=0.0) for s in signals]


def _num(text: str) -> float:
    return float(str(text).replace(",", "."))


def tracking(weekly: dict[str, pd.DataFrame], rows: list[dict[str, str]]) -> list[tuple[dict[str, str], Follow]]:
    out = []
    for r in rows:
        if r.get("strategy") != STRATEGY or r["symbol"] not in weekly:
            continue
        out.append((r, follow(weekly[r["symbol"]], r["date"], _num(r["stop"]))))
    return out


def planned_shares(symbol: str, close: float, stop: float) -> int:
    per = (close - stop) / fx_for(symbol)
    return int(math.floor(RISK_EUR / per)) if per > 0 else 0


CLUSTER_MIN = 3   # this many new signals in one sector count as one common risk


def held_sectors(tracked: list[tuple[dict[str, str], Follow]], sectors: Mapping[str, str]) -> set[str]:
    """Sectors with a position the user took (decision 'genommen') that is still waiting for entry or open."""
    return {sectors[r["symbol"]] for r, f in tracked
            if r.get("decision") == "genommen" and f.status in ("wartet", "offen") and sectors.get(r["symbol"])}


def format_message(signals: list[WSignal], tracked: list[tuple[dict[str, str], Follow]], today: dt.date,
                   market: Optional[sf.MarketState] = None, sectors: Optional[Mapping[str, str]] = None,
                   extra_lines: Sequence[str] = ()) -> str:
    sectors = sectors or {}
    held = held_sectors(tracked, sectors)
    lines = [f"*Weinstein Paper-Tracking {today:%d.%m.%Y}*", ""]
    head = ([sf.format_market_line(market)] if market is not None else []) + list(extra_lines)
    if head:
        lines += head
        if market is not None:
            lines.append("(Breite = Aktien im Aufwärtstrend. Ein Signal ist nur ein frischer Ausbruch dieser Woche, daher viel weniger.)")
        lines.append("")
    if signals:
        lines.append(f"Neue Signale ({len(signals)}), Einstieg zur Montagseröffnung, nur Beobachtung:")
        for s in signals[:15]:
            n = planned_shares(s.symbol, s.close, s.stop)
            size = f"{n} Stück bei 15 € Risiko" if n else "kein ganzes Stück: überspringen"
            sector = sectors.get(s.symbol, "")
            tag = (f" · {sector}" + (" ⚠ Sektor schon belegt" if sector in held else "")) if sector else ""
            lines.append(f"• {s.symbol}: Schluss {s.close}, Stop {s.stop}, Volumen {s.volume_x}×, {size}{tag}")
        if len(signals) > 15:
            lines.append(f"… und {len(signals) - 15} weitere (alle im Journal)")
        clusters = [(sec, n) for sec, n in Counter(sectors[s.symbol] for s in signals if sectors.get(s.symbol)).most_common()
                    if n >= CLUSTER_MIN]
        for sec, n in clusters:
            lines.append(f"Sektor-Häufung: {sec} {n} von {len(signals)} Signalen, hoch korreliert, Risiko zusammen rechnen.")
    else:
        lines.append("Keine neuen Signale diese Woche.")
    closed = [f.r for _, f in tracked if f.status == "geschlossen" and f.r is not None]
    opened = [(r, f) for r, f in tracked if f.status == "offen"]
    lines += ["", f"Bisher: {len(tracked)} Signale, {len(closed)} geschlossen, {len(opened)} offen."]
    if closed:
        lines.append(f"Geschlossen: Ø R {np.mean(closed):+.2f}, Treffer {np.mean([c > 0 for c in closed]):.0%}.")
    if len(closed) < MIN_CLOSED_FOR_JUDGEMENT:
        lines.append(f"Zu früh für ein Urteil (ab {MIN_CLOSED_FOR_JUDGEMENT} geschlossenen Trades). Backtest-Erwartung: Ø R etwa +0,2.")
    for r, f in opened[:10]:
        lines.append(f"• offen {r['symbol']} seit {r['date']}: {f.r:+.1f} R")
    lines.append("\nKeine Anlageberatung.")
    return "\n".join(lines)


def run_paper(today: Optional[dt.date] = None) -> int:
    from .big_universe import load_big_universe
    from .weekly_scan import completed_weekly

    today = today or dt.date.today()
    symbols = load_big_universe()
    own_benchmark = sf.MARKET_SYMBOL not in symbols   # the market symbol is only a reference, never a signal candidate
    data, _ = md.load_universe(symbols + [sf.MARKET_SYMBOL] if own_benchmark else symbols)
    spy_daily = data.pop(sf.MARKET_SYMBOL, None) if own_benchmark else data.get(sf.MARKET_SYMBOL)
    weekly = {s: completed_weekly(df, today) for s, df in data.items()}
    signals = find_signals(weekly)
    added = dip.append_journal(journal_rows(signals), strategy=STRATEGY)
    logger.info("Weinstein: %d Signale, %d neu im Journal", len(signals), added)
    journal = dip.read_journal()
    sectors: dict[str, str] = {}
    universe_lines: list[str] = []
    try:  # index membership and sectors: information only, the scan universe itself is not changed
        snap = us.snapshot(today)
        sectors = snap.members
        universe_lines = us.message_lines(snap, [s for s in symbols])
    except Exception:
        logger.exception("Indexliste fehlgeschlagen")
    market = None
    try:  # evaluation data only; a failure here must never stop the paper tracking itself
        if spy_daily is None:
            logger.warning("Marktsymbol %s nicht ladbar, keine Signal-Merkmale diese Woche", sf.MARKET_SYMBOL)
        else:
            market, n_feat = sf.update_features(weekly, completed_weekly(spy_daily, today), journal, sectors=sectors)
            logger.info("Signal-Merkmale: %d neue Zeilen", n_feat)
    except Exception:
        logger.exception("Signal-Merkmale fehlgeschlagen")
    try:  # weekly market table for the dashboard chart
        if spy_daily is not None:
            n_hist = sf.write_market_history(sf.market_history(weekly, completed_weekly(spy_daily, today), journal))
            logger.info("Markt-Verlauf: %d Wochen", n_hist)
    except Exception:
        logger.exception("Markt-Verlauf fehlgeschlagen")
    tracked = tracking(weekly, journal)
    message = format_message(signals, tracked, today, market, sectors, universe_lines)
    print(message)
    token, chat_id = get_telegram_credentials()
    if token and chat_id:
        send_telegram_message(token, chat_id, message)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.exit(run_paper())
