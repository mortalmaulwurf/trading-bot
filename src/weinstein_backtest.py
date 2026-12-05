"""Weinstein stage-2 breakout, per-trade test on the large universe (weekly bars).

Rules fixed BEFORE the run (literature values, no parameter search):
  stage 2:  weekly close above the 30-week average, the average rising over 4 weeks
  entry:    weekly close above the highest high of the previous 26 weeks, entry at the next weekly open
  volume:   breakout-week volume >= 1.5 x the average of the previous 10 weeks (variant "ohne Volumen" drops this)
  stop:     lowest low of the last 10 weeks (incl. the signal week)
  exit:     weekly close below the 30-week average, exit at the next weekly open (or the stop)
Decision rule (OOS = entries from 2022): avg R >= +0.25, bootstrap interval above 0, n >= 500 -> "Weinstein trägt".
Usage: python -m src.weinstein_backtest   (uses the daily cache from 'big')
"""
from __future__ import annotations

import pandas as pd

from . import backtest as bt
from . import big_backtest as bb

SMA_WEEKS = 30
SLOPE_WEEKS = 4
BREAKOUT_WEEKS = 26
VOLUME_WEEKS = 10
VOLUME_FACTOR = 1.5
STOP_WEEKS = 10
MIN_AVG_R = 0.25
MIN_OOS_TRADES = 500


def weinstein(df: pd.DataFrame, use_volume: bool = True) -> bt.Signals:
    close = df["Close"]
    sma = close.rolling(SMA_WEEKS).mean()
    entry = (close > sma) & (sma > sma.shift(SLOPE_WEEKS)) & (close > df["High"].shift(1).rolling(BREAKOUT_WEEKS).max())
    if use_volume:
        entry &= df["Volume"] >= VOLUME_FACTOR * df["Volume"].shift(1).rolling(VOLUME_WEEKS).mean()
    stop = df["Low"].rolling(STOP_WEEKS).min()
    return bt.Signals(entry.fillna(False), stop, (close < sma).fillna(False))


def without_volume(df: pd.DataFrame) -> bt.Signals:
    return weinstein(df, use_volume=False)


def decide(oos: bt.Stats, ci_low: float) -> str:
    if oos.n >= MIN_OOS_TRADES and oos.avg_r >= MIN_AVG_R and ci_low > 0:
        return "Weinstein trägt"
    return "Weinstein trägt nicht"


def _line(name: str, s: bt.Stats) -> str:
    return (f"  {name:<14} n={s.n:>5} · Ø R {s.avg_r:+.2f} · PF {s.profit_factor:.2f} · "
            f"Treffer {s.win_rate:.0%} · Ø R ohne besten {s.avg_r_without_best:+.2f}")


def main() -> int:
    from . import market_data as md
    from .big_universe import load_big_universe

    daily, _ = md.load_universe(load_big_universe(), years=12)
    weekly = {s: md.to_weekly(d) for s, d in daily.items()}
    weekly = {s: w for s, w in weekly.items() if len(w) > SMA_WEEKS + SLOPE_WEEKS + 5}
    print(f"Universum: {len(weekly)} Werte, Wochenbalken, Kosten 0,1 % je Seite\n")

    runs = {"mit Volumen (Hauptvariante)": bt.run_universe(weekly, weinstein),
            "ohne Volumen (Vergleich)": bt.run_universe(weekly, without_volume)}
    for label, trades in runs.items():
        is_t, oos_t = bt.split_is_oos(trades)
        print(f"Weinstein {label}:")
        print(_line("gesamt", bt.stats(trades)))
        print(_line("IS bis 2021", bt.stats(is_t)))
        print(_line("OOS ab 2022", bt.stats(oos_t)))
        print()
    main_trades = runs["mit Volumen (Hauptvariante)"]
    print("Je Einstiegsjahr (Hauptvariante):")
    for y, s in bb.by_year(main_trades).items():
        print(f"  {y}: n={s.n:>4} · Ø R {s.avg_r:+.2f} · PF {s.profit_factor:.2f}")
    oos = bt.split_is_oos(main_trades)[1]
    stress = bt.stats(bt.split_is_oos(bt.run_universe(weekly, weinstein, 2 * bt.COST_PER_SIDE))[1])
    s = bt.stats(oos)
    lo, hi = bb.bootstrap_ci(oos)
    print(f"\nOOS bei doppelten Kosten: Ø R {stress.avg_r:+.2f} · PF {stress.profit_factor:.2f}")
    print(f"OOS Hauptvariante: Ø R {s.avg_r:+.2f}, 95 %-Intervall {lo:+.2f} bis {hi:+.2f} (Monatsblöcke), n={s.n} → {decide(s, lo)}")
    print(f"\nEntscheidungsregel vorab: Ø R ≥ +{MIN_AVG_R:.2f}, Intervall > 0, n ≥ {MIN_OOS_TRADES} = Weinstein trägt.")
    print("Hinweis: aktuelle Konstituenten (Survivorship Bias), bereinigte Kurse, nur geschlossene Trades.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
