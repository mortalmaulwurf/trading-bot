"""F3 with a market filter, per-trade test on the large universe.

Single hypothesis, fixed BEFORE the run (no parameter search): F3 entries only when the S&P 500
(SPY) closes above its own 200-day average on the signal day. Everything else is unchanged.
Decision rule (OOS = entries from 2022): avg R >= +0.25, bootstrap interval above 0 and n >= 2000
-> "Filter trägt"; otherwise "Filter trägt nicht". The year pattern was seen before (data-snooping
risk), hence the stricter bar than for plain F3.
Usage: python -m src.regime_backtest
"""
from __future__ import annotations

import pandas as pd

from . import backtest as bt
from . import big_backtest as bb

REGIME_SYMBOL = "SPY"
REGIME_SMA = 200
MIN_AVG_R = 0.25
MIN_OOS_TRADES = 2000


def regime_series(spy: pd.DataFrame, sma: int = REGIME_SMA) -> pd.Series:
    """True on days when SPY closes above its own SMA (known at that day's close)."""
    close = spy["Close"]
    return (close > close.rolling(sma).mean()).fillna(False)


def f3_with_regime(regime: pd.Series) -> bt.Strategy:
    def strategy(df: pd.DataFrame) -> bt.Signals:
        base = bt.f3(df)
        ok = regime.reindex(df.index, method="ffill").fillna(False).astype(bool)
        return bt.Signals(base.entry & ok, base.stop, base.exit_close)
    return strategy


def decide(oos: bt.Stats, ci_low: float) -> str:
    if oos.n >= MIN_OOS_TRADES and oos.avg_r >= MIN_AVG_R and ci_low > 0:
        return "Filter trägt"
    return "Filter trägt nicht"


def _line(name: str, s: bt.Stats) -> str:
    return (f"  {name:<22} n={s.n:>5} · Ø R {s.avg_r:+.2f} · PF {s.profit_factor:.2f} · "
            f"Treffer {s.win_rate:.0%} · Ø R ohne besten {s.avg_r_without_best:+.2f}")


def main() -> int:
    from . import market_data as md
    from .big_universe import load_big_universe

    symbols = load_big_universe()
    data, issues = md.load_universe(symbols, years=12)
    spy, _ = md.load_history(REGIME_SYMBOL, years=12)
    regime = regime_series(spy)
    print(f"Universum: {len(data)} Werte · Marktfilter: {REGIME_SYMBOL} über SMA{REGIME_SMA} "
          f"an {regime.mean():.0%} der Tage\n")

    plain = bt.run_universe(data, bt.f3)
    filt = bt.run_universe(data, f3_with_regime(regime))
    stress = bt.run_universe(data, f3_with_regime(regime), 2 * bt.COST_PER_SIDE)
    for label, sample in (("F3 ohne Filter", plain), ("F3 mit Marktfilter", filt)):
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
    s, s2 = bt.stats(oos), bt.stats(bt.split_is_oos(stress)[1])
    lo, hi = bb.bootstrap_ci(oos)
    print(f"\nOOS mit Filter bei doppelten Kosten: Ø R {s2.avg_r:+.2f} · PF {s2.profit_factor:.2f}")
    print(f"OOS mit Filter: Ø R {s.avg_r:+.2f}, 95 %-Intervall {lo:+.2f} bis {hi:+.2f} (Monatsblöcke), n={s.n} → {decide(s, lo)}")
    print(f"\nEntscheidungsregel vorab: Ø R ≥ +{MIN_AVG_R:.2f}, Intervall > 0, n ≥ {MIN_OOS_TRADES} = Filter trägt.")
    print("Hinweis: Jahresmuster vorher bekannt (Data-Snooping-Risiko), aktuelle Konstituenten (Survivorship Bias), bereinigte Kurse.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
