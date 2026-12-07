"""Weinstein breakout with the market filter of Weinstein's original rule, per-trade test on the large universe.

Single hypothesis, fixed BEFORE the first run (literature value, no parameter search):
  filter:  enter only when the S&P 500 (SPY) is itself in stage 2 in the signal week, i.e. its weekly close is above
           its own 30-week average and that average is higher than 4 weeks ago (the same trend condition as the
           stock entry in src/weinstein_backtest.py). Known at the weekly close, entry stays at the next open.
  rest:    everything else exactly as in src/weinstein_backtest.py (rules, stop, exit, costs, universe).
Decision rule (OOS = entries from 2022), stricter than plain Weinstein (+0.25) because the year pattern
(strong 2016/17, weak 2019/2021/2026) was seen before the test (data-snooping risk):
  avg R >= +0.30, 95 % interval (monthly blocks) above 0, n >= 400  ->  "Marktfilter trägt"; otherwise "trägt nicht".
  n >= 400 because the filter removes entries; the unfiltered OOS sample has 864 trades.
Information only, not part of the decision: in-sample result, per year, double costs, and the entries the filter
removed (if they earn about the same, the filter only throws trades away and adds no edge).
The F3 market filter (SPY above SMA200) did not help; this test may come out the same way.
Usage: python -m src.weinstein_regime_backtest   (./update.sh weinstein-regime, uses the cache from 'big')
"""
from __future__ import annotations

import pandas as pd

from . import backtest as bt
from . import big_backtest as bb
from .weinstein_backtest import SLOPE_WEEKS, SMA_WEEKS, weinstein

REGIME_SYMBOL = "SPY"
MIN_AVG_R = 0.30
MIN_OOS_TRADES = 400


def market_regime(spy_weekly: pd.DataFrame) -> pd.Series:
    """True in weeks when SPY is in stage 2 (close above a rising 30-week average), known at that week's close."""
    close = spy_weekly["Close"]
    sma = close.rolling(SMA_WEEKS).mean()
    return ((close > sma) & (sma > sma.shift(SLOPE_WEEKS))).fillna(False)


def _aligned(regime: pd.Series, index: pd.Index) -> pd.Series:
    return regime.reindex(index, method="ffill").fillna(False).astype(bool)


def weinstein_with_regime(regime: pd.Series) -> bt.Strategy:
    def strategy(df: pd.DataFrame) -> bt.Signals:
        base = weinstein(df)
        return bt.Signals(base.entry & _aligned(regime, df.index), base.stop, base.exit_close)
    return strategy


def weinstein_blocked_by_regime(regime: pd.Series) -> bt.Strategy:
    """The entries the filter removes (diagnostic only)."""
    def strategy(df: pd.DataFrame) -> bt.Signals:
        base = weinstein(df)
        return bt.Signals(base.entry & ~_aligned(regime, df.index), base.stop, base.exit_close)
    return strategy


def decide(oos: bt.Stats, ci_low: float) -> str:
    if oos.n >= MIN_OOS_TRADES and oos.avg_r >= MIN_AVG_R and ci_low > 0:
        return "Marktfilter trägt"
    return "Marktfilter trägt nicht"


def _line(name: str, s: bt.Stats) -> str:
    return (f"  {name:<22} n={s.n:>5} · Ø R {s.avg_r:+.2f} · PF {s.profit_factor:.2f} · "
            f"Treffer {s.win_rate:.0%} · Ø R ohne besten {s.avg_r_without_best:+.2f}")


def main() -> int:
    from . import market_data as md
    from .big_universe import load_big_universe

    daily, _ = md.load_universe(load_big_universe(), years=12)
    spy_daily, _ = md.load_history(REGIME_SYMBOL, years=12)
    weekly = {s: md.to_weekly(d) for s, d in daily.items()}
    weekly = {s: w for s, w in weekly.items() if len(w) > SMA_WEEKS + SLOPE_WEEKS + 5}
    regime = market_regime(md.to_weekly(spy_daily))
    print(f"Universum: {len(weekly)} Werte, Wochenbalken, Kosten 0,1 % je Seite · "
          f"Marktfilter: {REGIME_SYMBOL} in Phase 2 in {regime.mean():.0%} der Wochen\n")

    plain = bt.run_universe(weekly, weinstein)
    filt = bt.run_universe(weekly, weinstein_with_regime(regime))
    blocked = bt.run_universe(weekly, weinstein_blocked_by_regime(regime))
    for label, sample in (("Weinstein ohne Filter", plain), ("Weinstein mit Marktfilter", filt),
                          ("vom Filter entfernt", blocked)):
        is_t, oos_t = bt.split_is_oos(sample)
        print(f"{label}:")
        print(_line("gesamt", bt.stats(sample)))
        print(_line("IS bis 2021", bt.stats(is_t)))
        print(_line("OOS ab 2022", bt.stats(oos_t)))
    print("\nJe Einstiegsjahr (ohne Filter → mit Filter):")
    a, b = bb.by_year(plain), bb.by_year(filt)
    for y in a:
        sb = b.get(y)
        right = f"n={sb.n:>4} · Ø R {sb.avg_r:+.2f}" if sb else "keine Trades"
        print(f"  {y}: n={a[y].n:>4} · Ø R {a[y].avg_r:+.2f}  →  {right}")
    oos = bt.split_is_oos(filt)[1]
    s = bt.stats(oos)
    stress = bt.stats(bt.split_is_oos(bt.run_universe(weekly, weinstein_with_regime(regime), 2 * bt.COST_PER_SIDE))[1])
    lo, hi = bb.bootstrap_ci(oos)
    print(f"\nOOS mit Filter bei doppelten Kosten: Ø R {stress.avg_r:+.2f} · PF {stress.profit_factor:.2f}")
    print(f"OOS mit Filter: Ø R {s.avg_r:+.2f}, 95 %-Intervall {lo:+.2f} bis {hi:+.2f} (Monatsblöcke), n={s.n} → {decide(s, lo)}")
    print(f"\nEntscheidungsregel vorab: Ø R ≥ +{MIN_AVG_R:.2f}, Intervall > 0, n ≥ {MIN_OOS_TRADES} = Marktfilter trägt.")
    print("Kontrolle: die Zeile 'Weinstein ohne Filter' muss zu weinstein_backtest passen (n=2119, OOS Ø R +0,23).")
    print("Hinweis: Jahresmuster vorher bekannt (Data-Snooping-Risiko), aktuelle Konstituenten (Survivorship Bias), "
          "bereinigte Kurse, nur geschlossene Trades.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
