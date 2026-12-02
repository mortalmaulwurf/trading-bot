"""Backtest-Modul (Bauplan Schritt 4): Einzel-Trade-Simulation, Kosten, Prüfregeln.

Simuliert je Symbol eine Position nach der anderen. Signale entstehen am Tagesschluss,
Einstieg zur nächsten Eröffnung. Ergebnis je Trade in R (Risiko = Einstieg − Stopp), nach
Kosten. Die Prüfregeln aus dem Bauplan (Abschnitt 5) stehen als Konstanten und werden nicht
nachjustiert. Kein Portfolio-Test: Drawdown-Grenze wird dort geprüft.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
import pandas as pd

COST_PER_SIDE = 0.001  # 0.1 % per side, doubled for the stress test
IS_END = pd.Timestamp("2021-12-31")

# Pass rules (Bauplan section 5)
MIN_TRADES = 30
MIN_PF = 1.3
MIN_PF_DOUBLE_COST = 1.2
MIN_OOS_SHARE_OF_IS = 0.5


@dataclass(frozen=True)
class Signals:
    """Per-bar strategy output. Both series share the daily index of the price data."""
    entry: pd.Series        # bool: enter at next open
    stop: pd.Series         # float: stop price valid for an entry signalled on that bar
    exit_close: pd.Series   # bool: exit at next open when position is open


Strategy = Callable[[pd.DataFrame], Signals]


@dataclass(frozen=True)
class Trade:
    symbol: str
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry: float
    exit: float
    stop: float
    r: float  # net of costs


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    prev = df["Close"].shift(1)
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def f3(df: pd.DataFrame, breakout: int = 20, exit_days: int = 20, stop_atr: float = 3.0, sma: int = 200) -> Signals:
    """Trend-following breakout F3 (regeltest 24.11.2026)."""
    close = df["Close"]
    entry = (close > df["High"].shift(1).rolling(breakout).max()) & (close > close.rolling(sma).mean())
    stop = close - stop_atr * atr(df)
    exit_close = close < df["Low"].shift(1).rolling(exit_days).min()
    return Signals(entry.fillna(False), stop, exit_close.fillna(False))


def simulate(
    symbol: str, df: pd.DataFrame, strategy: Strategy, cost: float = COST_PER_SIDE, state: Optional[dict] = None
) -> list[Trade]:
    """Closed trades. If `state` is given, it receives the still-open position (or None) under "open"."""
    sig = strategy(df)
    o, h, l = df["Open"].to_numpy(), df["High"].to_numpy(), df["Low"].to_numpy()
    entry_sig, stop_sig, exit_sig = sig.entry.to_numpy(), sig.stop.to_numpy(), sig.exit_close.to_numpy()
    idx = df.index
    trades: list[Trade] = []
    in_pos, pos_entry, pos_stop, pos_date = False, 0.0, 0.0, None

    def close_trade(i: int, price: float) -> None:
        nonlocal in_pos
        risk = pos_entry - pos_stop
        pnl = price * (1 - cost) - pos_entry * (1 + cost)
        trades.append(Trade(symbol, pos_date, idx[i], pos_entry, price, pos_stop, pnl / risk))
        in_pos = False

    for i in range(1, len(df)):
        if in_pos:
            if o[i] <= pos_stop:
                close_trade(i, o[i])  # gap through the stop
            elif l[i] <= pos_stop:
                close_trade(i, pos_stop)
            elif exit_sig[i - 1]:
                close_trade(i, o[i])
        if not in_pos and entry_sig[i - 1]:
            stop = stop_sig[i - 1]
            if np.isfinite(stop) and o[i] > stop:
                in_pos, pos_entry, pos_stop, pos_date = True, o[i], stop, idx[i]
                if l[i] <= pos_stop:  # stopped out on the entry day
                    close_trade(i, pos_stop)
    if state is not None:
        state["open"] = {"entry_date": pos_date, "entry": pos_entry, "stop": pos_stop} if in_pos else None
    return trades  # a still-open position is not counted


def run_universe(
    data: dict[str, pd.DataFrame], strategy: Strategy, cost: float = COST_PER_SIDE
) -> list[Trade]:
    out: list[Trade] = []
    for symbol, df in data.items():
        out.extend(simulate(symbol, df, strategy, cost))
    return sorted(out, key=lambda t: t.entry_date)


@dataclass(frozen=True)
class Stats:
    n: int
    avg_r: float
    profit_factor: float
    win_rate: float
    avg_r_without_best: float


def stats(trades: list[Trade]) -> Stats:
    r = np.array([t.r for t in trades], dtype=float)
    if r.size == 0:
        return Stats(0, 0.0, 0.0, 0.0, 0.0)
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    pf = float("inf") if losses == 0 and wins > 0 else (wins / losses if losses > 0 else 0.0)
    without_best = np.delete(r, r.argmax())
    return Stats(int(r.size), float(r.mean()), float(pf), float((r > 0).mean()),
                 float(without_best.mean()) if without_best.size else 0.0)


def split_is_oos(trades: list[Trade]) -> tuple[list[Trade], list[Trade]]:
    return [t for t in trades if t.entry_date <= IS_END], [t for t in trades if t.entry_date > IS_END]


@dataclass(frozen=True)
class Verdict:
    passed: bool
    checks: dict[str, bool]
    notes: dict[str, float]


def evaluate(
    trades: list[Trade],
    trades_double_cost: list[Trade],
    plateau_trades: list[list[Trade]],
    f3_trades: list[Trade],
) -> Verdict:
    """Apply the six pass rules. All of them must hold; none is relaxed."""
    s, s2 = stats(trades), stats(trades_double_cost)
    is_t, oos_t = split_is_oos(trades)
    is_s, oos_s = stats(is_t), stats(oos_t)
    checks = {
        "min_30_trades": s.n >= MIN_TRADES,
        "pf_1_3_and_1_2_at_double_cost": s.profit_factor >= MIN_PF and s2.profit_factor >= MIN_PF_DOUBLE_COST,
        "is_oos_positive_oos_half_of_is": (
            is_s.n > 0 and oos_s.n > 0 and is_s.avg_r > 0 and oos_s.avg_r > 0
            and oos_s.avg_r >= MIN_OOS_SHARE_OF_IS * is_s.avg_r
        ),
        "positive_without_best_trade": s.avg_r_without_best > 0,
        "parameter_plateau": bool(plateau_trades) and all(
            stats(t).avg_r > 0 and stats(t).profit_factor >= 1.0 for t in plateau_trades
        ),
        "better_than_f3_per_trade": s.avg_r > stats(f3_trades).avg_r,
    }
    notes = {"n": s.n, "avg_r": s.avg_r, "pf": s.profit_factor, "pf_double": s2.profit_factor,
             "avg_r_is": is_s.avg_r, "avg_r_oos": oos_s.avg_r, "avg_r_f3": stats(f3_trades).avg_r}
    return Verdict(all(checks.values()), checks, notes)


def report(name: str, v: Verdict) -> str:
    lines = [f"{name}: {'BESTANDEN' if v.passed else 'DURCHGEFALLEN'}"]
    lines += [f"  {'✓' if ok else '✗'} {key}" for key, ok in v.checks.items()]
    lines.append("  " + " · ".join(f"{k}={val:.3g}" for k, val in v.notes.items()))
    return "\n".join(lines)


def main() -> int:
    """F3 baseline on the configured universe: python -m src.backtest"""
    from . import market_data as md
    from .weekly_scan import load_universe_config

    data, issues = md.load_universe(list(load_universe_config()), years=12)
    if issues:
        print(md.format_issues(issues))
    for label, cost in (("Kosten 0,1 %", COST_PER_SIDE), ("Kosten 0,2 % (Stress)", 2 * COST_PER_SIDE)):
        trades = run_universe(data, f3, cost)
        is_t, oos_t = split_is_oos(trades)
        for name, t in (("gesamt", trades), ("IS bis 2021", is_t), ("OOS ab 2022", oos_t)):
            s = stats(t)
            print(f"F3 {label} {name}: n={s.n} Ø R={s.avg_r:+.2f} PF={s.profit_factor:.2f} "
                  f"Trefferquote={s.win_rate:.0%} ohne bester Trade={s.avg_r_without_best:+.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
