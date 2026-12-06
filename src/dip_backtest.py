"""Backtest der Dip-Liste mit exakt den Regeln des Bots, gemessen gegen F3.

Ausführung: python -m src.dip_backtest   (auf dem NAS: ./update.sh dip-backtest)

Signal: an jedem Tagesschluss dieselbe Prüfung wie im Abendlauf (Wochen-Scan Phase 2 + RS > 0
aus abgeschlossenen Wochen, dann dip_scan.evaluate_symbol). Einstieg zur nächsten Eröffnung.
Ausstieg nach dem Regelwerk (Plan):
  - Stop wie im Signal; Kurs läuft 1 R ins Plus -> Stop auf Einstand
  - Ziel erreicht -> halbe Position raus, Stop mindestens Einstand
  - Rest: Stop zieht unter das Tief der letzten 10 Tage nach; Wochenschluss unter der
    30-Wochen-Linie -> Rest raus zur nächsten Eröffnung
Zum Vergleich läuft „Ziel oder Stop" (ganze Position) mit. Ergebnis je Trade in R nach Kosten.
Nicht simuliert: Positionslimit (max. 3), Zahlentermine, Wechselkurse.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from typing import Optional

import numpy as np
import pandas as pd

from . import backtest as bt
from . import dip_scan as dip
from . import market_data as md
from .weekly_scan import FLAT_BAND, RS_SMA_WEEKS, SLOPE_WEEKS, SMA_WEEKS, benchmark_for
from .zones import Zones, compute_zones

TRAIL_LOW_DAYS = 10
MIN_HISTORY = 300  # daily bars before the first signal (zones need 150, weekly scan 56 weeks)


def trend_mask(daily: pd.DataFrame, bench: pd.DataFrame) -> pd.Series:
    """Per day: was the last completed week in stage 2 with positive relative strength?"""
    w = md.to_weekly(daily)["Close"]
    b = md.to_weekly(bench)["Close"]
    sma = w.rolling(SMA_WEEKS).mean()
    slope = sma / sma.shift(SLOPE_WEEKS) - 1
    stage2 = (slope > FLAT_BAND) & (w > sma)
    ratio = (w / b).dropna()
    rs = ratio / ratio.rolling(RS_SMA_WEEKS).mean() - 1
    weekly_ok = (stage2 & (rs.reindex(w.index) > 0)).fillna(False)
    # weekly label = Friday of that week; on day t only weeks with label <= t are complete
    return weekly_ok.reindex(daily.index, method="ffill").fillna(False).astype(bool)


def below_30w(daily: pd.DataFrame) -> pd.Series:
    """Per day: last completed weekly close below its 30-week average (trend broken)."""
    w = md.to_weekly(daily)["Close"]
    weekly = (w < w.rolling(SMA_WEEKS).mean()).fillna(False)
    return weekly.reindex(daily.index, method="ffill").fillna(False).astype(bool)


@dataclass
class _Pos:
    entry: float
    stop: float
    risk: float
    target: float
    date: pd.Timestamp
    initial_stop: float
    half_done: bool = False
    realized: float = 0.0   # sum of size * net exit value already closed
    size: float = 1.0       # remaining fraction


def simulate_dip(
    symbol: str,
    daily: pd.DataFrame,
    bench: pd.DataFrame,
    rules: dip.DipRules = dip.RULES,
    cost: float = bt.COST_PER_SIDE,
    exit_mode: str = "plan",
    zones_cache: Optional[dict[tuple[str, int], Zones]] = None,
    entry_block: Optional[np.ndarray] = None,
    signal_cache: Optional[dict[tuple[str, int], tuple]] = None,
) -> list[bt.Trade]:
    """entry_block: bool per bar, True = no entry on that day (earnings filter); signal_cache: reuse of evaluate_symbol results."""
    cache = zones_cache if zones_cache is not None else {}
    ok = trend_mask(daily, bench).to_numpy()
    broken = below_30w(daily).to_numpy()
    o, h, l = (daily[c].to_numpy() for c in ("Open", "High", "Low"))
    idx = daily.index
    trades: list[bt.Trade] = []
    pos: Optional[_Pos] = None

    def zones_at(i: int):
        def fn(df: pd.DataFrame) -> Zones:
            key = (symbol, i)
            if key not in cache:
                cache[key] = compute_zones(df)
            return cache[key]
        return fn

    def close_part(price: float, fraction: float) -> None:
        pos.realized += fraction * (price * (1 - cost) - pos.entry * (1 + cost))
        pos.size -= fraction

    def finish(i: int, price: float) -> None:
        nonlocal pos
        close_part(price, pos.size)
        trades.append(bt.Trade(symbol, pos.date, idx[i], pos.entry, price, pos.initial_stop, pos.realized / pos.risk))
        pos = None

    signal: Optional[dip.DipCandidate] = None
    for i in range(MIN_HISTORY, len(daily)):
        # 1) enter at today's open on yesterday's signal
        if pos is None and signal is not None:
            planned_risk = signal.close - signal.stop
            blocked = entry_block is not None and bool(entry_block[i])
            if planned_risk > 0 and signal.stop < o[i] < signal.target and not blocked:
                # position size is fixed at the signal (15 EUR / (close - stop)), as on the dashboard;
                # R is measured against that planned risk, not against the gap-shrunk risk at the open
                pos = _Pos(o[i], signal.stop, planned_risk, signal.target, idx[i], signal.stop)
            signal = None
        # 2) manage the open position during today's bar (stop is checked before the target: conservative)
        if pos is not None:
            if o[i] <= pos.stop:
                finish(i, o[i])
            elif l[i] <= pos.stop:
                finish(i, pos.stop)
            elif exit_mode == "simple":
                if h[i] >= pos.target:
                    finish(i, max(o[i], pos.target))
            else:
                if not pos.half_done and h[i] >= pos.target:
                    close_part(max(o[i], pos.target), 0.5)
                    pos.half_done = True
                    pos.stop = max(pos.stop, pos.entry)
        # 3) after today's close: move stops, check weekly trend exit, look for a new signal
        if pos is not None and exit_mode == "plan":
            if h[i] >= pos.entry + pos.risk:
                pos.stop = max(pos.stop, pos.entry)
            if pos.half_done:
                pos.stop = max(pos.stop, float(l[max(0, i - TRAIL_LOW_DAYS + 1): i + 1].min()))
            if broken[i] and i + 1 < len(daily):
                finish(i + 1, o[i + 1])
                continue
        if pos is None and ok[i]:
            key = (symbol, i)
            if signal_cache is not None and key in signal_cache:
                cand, stage = signal_cache[key]
            else:
                cand, stage = dip.evaluate_symbol(symbol, symbol, daily.iloc[: i + 1], rules, zones_at(i))
                if signal_cache is not None:
                    signal_cache[key] = (cand, stage)
            signal = cand if stage == "ok" else None
    return trades  # a still-open position is not counted


def run(
    data: dict[str, pd.DataFrame],
    rules: dip.DipRules = dip.RULES,
    cost: float = bt.COST_PER_SIDE,
    exit_mode: str = "plan",
    zones_cache: Optional[dict] = None,
) -> list[bt.Trade]:
    out: list[bt.Trade] = []
    for sym, df in data.items():
        bench = benchmark_for(sym)
        if bench == sym or bench not in data or len(df) <= MIN_HISTORY:
            continue
        try:
            out.extend(simulate_dip(sym, df, data[bench], rules, cost, exit_mode, zones_cache))
        except ValueError as exc:  # e.g. too little history for zones
            print(f"{sym}: übersprungen ({exc})", file=sys.stderr)
    return sorted(out, key=lambda t: t.entry_date)


PLATEAU = [
    ("Rücksetzer 4 %", {"dip_min_pct": 4.0}), ("Rücksetzer 6 %", {"dip_min_pct": 6.0}),
    ("Zone 1,0 %", {"zone_tol_pct": 1.0}), ("Zone 2,0 %", {"zone_tol_pct": 2.0}),
    ("CRV 1,75", {"min_crv": 1.75}), ("CRV 2,5", {"min_crv": 2.5}),
]


def line(label: str, trades: list[bt.Trade]) -> str:
    s = bt.stats(trades)
    return (f"{label}: n={s.n} Ø R={s.avg_r:+.2f} PF={s.profit_factor:.2f} "
            f"Trefferquote={s.win_rate:.0%} ohne bester Trade={s.avg_r_without_best:+.2f}")


def main() -> int:
    from .weekly_scan import load_universe_config

    data, issues = md.load_universe(list(load_universe_config()), years=12)
    if issues:
        print(md.format_issues(issues))
    cache: dict = {}
    print("Rechne … (Preiszonen werden je Signaltag berechnet, das dauert einige Minuten)", flush=True)

    plan = run(data, cost=bt.COST_PER_SIDE, zones_cache=cache)
    plan2 = run(data, cost=2 * bt.COST_PER_SIDE, zones_cache=cache)
    simple = run(data, cost=bt.COST_PER_SIDE, exit_mode="simple", zones_cache=cache)
    f3 = bt.run_universe(data, bt.f3, bt.COST_PER_SIDE)

    is_t, oos_t = bt.split_is_oos(plan)
    print(line("Dip Plan-Ausstieg gesamt", plan))
    print(line("Dip Plan-Ausstieg IS bis 2021", is_t))
    print(line("Dip Plan-Ausstieg OOS ab 2022", oos_t))
    print(line("Dip Plan-Ausstieg Kosten 0,2 %", plan2))
    print(line("Dip Ziel oder Stop (Vergleich)", simple))
    print(line("F3 (Messlatte)", f3))

    plateau = []
    for label, change in PLATEAU:
        t = run(data, rules=replace(dip.RULES, **change), zones_cache=cache)
        plateau.append(t)
        print(line(f"Plateau {label}", t))

    if plan:
        worst = sorted(plan, key=lambda t: t.r)[:3]
        print("Schlechteste Trades: " + " · ".join(
            f"{t.symbol} {t.entry_date:%d.%m.%Y} {t.r:+.1f} R (Einstieg {t.entry:.2f}, Stop {t.stop:.2f}, Ausstieg {t.exit:.2f})" for t in worst))
        hold = np.array([(t.exit_date - t.entry_date).days for t in plan])
        print(f"Haltedauer Plan-Ausstieg: Median {np.median(hold):.0f} Tage, 90 % unter {np.percentile(hold, 90):.0f} Tagen")
        per_year = pd.Series([t.entry_date.year for t in plan]).value_counts().sort_index()
        print("Trades je Jahr: " + " · ".join(f"{y}: {n}" for y, n in per_year.items()))
    print()
    print(bt.report("Dip-Regel (Plan-Ausstieg)", bt.evaluate(plan, plan2, plateau, f3)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
