"""F3 per-trade test on a large universe (S&P 500 + Nasdaq 100, current constituents).

Question: is the per-trade edge of F3 real, or was it an effect of the small 30-stock universe?
Decision rule fixed BEFORE the run (OOS = entries from 2022):
  OOS avg R >= 0.20 and the 95 % interval (block bootstrap by entry month) above 0  -> "Signal trägt"
  OOS avg R <  0.15                                                                    -> "Edge zu schwach"
  otherwise                                                                            -> "unklar"
Usage: python -m src.big_backtest [--refresh]   (first run downloads ~500 histories, takes a while)
"""
from __future__ import annotations

import sys

import numpy as np

from . import backtest as bt

BOOT_RUNS = 2000
TRUE_AVG_R = 0.20
WEAK_AVG_R = 0.15


def by_year(trades: list[bt.Trade]) -> dict[int, bt.Stats]:
    years = sorted({t.entry_date.year for t in trades})
    return {y: bt.stats([t for t in trades if t.entry_date.year == y]) for y in years}


def bootstrap_ci(trades: list[bt.Trade], runs: int = BOOT_RUNS, seed: int = 1) -> tuple[float, float]:
    """95 % interval of the mean R; whole entry months are resampled (signals cluster in time)."""
    if not trades:
        return 0.0, 0.0
    groups: dict[tuple[int, int], list[float]] = {}
    for t in trades:
        groups.setdefault((t.entry_date.year, t.entry_date.month), []).append(t.r)
    sums = np.array([sum(v) for v in groups.values()])
    counts = np.array([len(v) for v in groups.values()])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(sums), size=(runs, len(sums)))
    means = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def decide(oos: bt.Stats, ci_low: float) -> str:
    if oos.n >= bt.MIN_TRADES and oos.avg_r >= TRUE_AVG_R and ci_low > 0:
        return "Signal trägt"
    if oos.avg_r < WEAK_AVG_R:
        return "Edge zu schwach"
    return "unklar"


def _line(name: str, s: bt.Stats) -> str:
    return (f"  {name:<18} n={s.n:>5} · Ø R {s.avg_r:+.2f} · PF {s.profit_factor:.2f} · "
            f"Treffer {s.win_rate:.0%} · Ø R ohne besten {s.avg_r_without_best:+.2f}")


def main(argv: list[str] | None = None) -> int:
    from . import market_data as md
    from .big_universe import load_big_universe
    from .weekly_scan import load_universe_config

    argv = sys.argv[1:] if argv is None else argv
    symbols = load_big_universe(refresh="--refresh" in argv)
    print(f"Universum: {len(symbols)} Symbole (aktuelle Konstituenten S&P 500 + Nasdaq 100, Survivorship Bias bleibt)")
    data, issues = md.load_universe(symbols, years=12)
    errors = [i for i in issues if i.severity == "error"]
    print(f"Geladen: {len(data)} · Fehler: {len(errors)} · Warnungen: {len(issues) - len(errors)}")
    own = set(load_universe_config())
    print(f"darunter {len(own & set(data))} der ursprünglichen 30 Werte\n")

    trades = bt.run_universe(data, bt.f3, bt.COST_PER_SIDE)
    stress = bt.run_universe(data, bt.f3, 2 * bt.COST_PER_SIDE)
    new_only = [t for t in trades if t.symbol not in own]
    for label, sample in (("Alle Werte", trades), ("Ohne die ursprünglichen 30", new_only)):
        is_t, oos_t = bt.split_is_oos(sample)
        print(f"{label} (Kosten 0,1 % je Seite):")
        print(_line("gesamt", bt.stats(sample)))
        print(_line("IS bis 2021", bt.stats(is_t)))
        print(_line("OOS ab 2022", bt.stats(oos_t)))
        print()
    print("Je Einstiegsjahr (alle Werte):")
    for y, s in by_year(trades).items():
        print(f"  {y}: n={s.n:>4} · Ø R {s.avg_r:+.2f} · PF {s.profit_factor:.2f}")
    print()
    oos_all = bt.split_is_oos(trades)[1]
    oos_new = bt.split_is_oos(new_only)[1]
    s_stress = bt.stats(bt.split_is_oos(stress)[1])
    print(f"OOS bei doppelten Kosten: Ø R {s_stress.avg_r:+.2f} · PF {s_stress.profit_factor:.2f}")
    for label, sample in (("alle Werte", oos_all), ("ohne die 30", oos_new)):
        s = bt.stats(sample)
        lo, hi = bootstrap_ci(sample)
        print(f"OOS {label}: Ø R {s.avg_r:+.2f}, 95 %-Intervall {lo:+.2f} bis {hi:+.2f} (Monatsblöcke) → {decide(s, lo)}")
    print("\nEntscheidungsregel vorab: ≥ +0,20 R und Intervall > 0 = Signal trägt · < +0,15 R = Edge zu schwach · sonst unklar.")
    print("Hinweis: aktuelle Konstituenten (Survivorship Bias), bereinigte Kurse; ein gutes Ergebnis ist eine Obergrenze, ein schlechtes ein klares Nein.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
