"""F3: Einstieg am nächsten Open (Baseline) gegen Warten auf den Retest des Ausbruchslevels.

Aufruf: python -m src.retest_backtest   (oder ./update.sh retest)

Paarvergleich je Signal: Für jeden Trade, den die F3-Baseline eingeht, wird dasselbe Signal noch einmal
mit einer Limit-Order am Ausbruchslevel (20-Tage-Hoch des Signaltags) simuliert. Die Order gilt
`window` Handelstage ab dem Folgetag. Stop und Ausstieg sind wie bei F3 (Signal-Schluss − 3 ATR, Schluss
unter 20-Tage-Tief → Verkauf zum nächsten Open).

Wichtig: Nicht gefüllte Signale zählen mit 0 R. Wer nur die gefüllten Trades vergleicht, misst falsch,
denn die stärksten Ausbrüche kommen oft nie zurück und fehlen dann in der Retest-Statistik.
Die Positionen überlappen sich im Paarvergleich nicht gegenseitig (jedes Signal einzeln), Portfolio-Effekte
sind nicht abgebildet. R = Ergebnis / (Einstieg − Stop), also bei festem Risiko je Trade vergleichbar.

Entscheidungsregel (vor dem Lauf festgelegt, wird nicht nachjustiert): Der Retest gilt nur als besser, wenn
im Fenster von 10 Tagen die mittlere Differenz je Signal (Retest − Baseline) in IS und OOS positiv ist,
der t-Wert gesamt ≥ 2 ist, die Differenz bei doppelten Kosten positiv bleibt und die Fenster 5 und 20 Tage
ebenfalls positiv sind.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from . import backtest as bt

LEVEL_DAYS = 20
WINDOWS = (5, 10, 20)
MIN_T = 2.0


@dataclass(frozen=True)
class Pair:
    symbol: str
    signal_date: pd.Timestamp
    base: bt.Trade
    retest: Optional[bt.Trade]
    reason: str                  # gefüllt | verfallen | Stop vor Füllung | Ausstieg vor Füllung | Level unter Stop | offen
    days_to_fill: Optional[int]


def _try_retest(
    o: np.ndarray, h: np.ndarray, l: np.ndarray, exit_sig: np.ndarray,
    s: int, level: float, stop: float, window: int, cost: float,
) -> tuple[Optional[tuple[int, int, float, float, float]], str]:
    """Limit buy at `level` after signal bar `s`. Returns ((fill_i, exit_i, fill, exit_price, r), reason)."""
    n = len(o)
    if not (np.isfinite(level) and np.isfinite(stop)) or level <= stop:
        return None, "Level unter Stop"
    for j in range(s + 1, min(s + window, n - 1) + 1):
        if exit_sig[j - 1]:
            return None, "Ausstieg vor Füllung"
        if o[j] <= stop:
            return None, "Stop vor Füllung"
        if l[j] <= level:
            fill = min(o[j], level)           # opens below the limit: filled at the open
            risk = fill - stop
            exit_i, price = None, 0.0
            if l[j] <= stop:                  # same-day stop: conservative, the stop counts
                exit_i, price = j, stop
            else:
                for k in range(j + 1, n):
                    if o[k] <= stop:
                        exit_i, price = k, o[k]
                    elif l[k] <= stop:
                        exit_i, price = k, stop
                    elif exit_sig[k - 1]:
                        exit_i, price = k, o[k]
                    if exit_i is not None:
                        break
            if exit_i is None:
                return None, "offen"
            r = (price * (1 - cost) - fill * (1 + cost)) / risk
            return (j, exit_i, fill, price, r), "gefüllt"
    return None, "verfallen"


def retest_pairs(symbol: str, df: pd.DataFrame, window: int = 10, cost: float = bt.COST_PER_SIDE) -> list[Pair]:
    base_trades = bt.simulate(symbol, df, bt.f3, cost)
    if not base_trades:
        return []
    o, h, l = df["Open"].to_numpy(), df["High"].to_numpy(), df["Low"].to_numpy()
    exit_sig = bt.f3(df).exit_close.to_numpy()
    level = df["High"].shift(1).rolling(LEVEL_DAYS).max().to_numpy()
    idx = df.index
    pairs: list[Pair] = []
    for t in base_trades:
        s = int(idx.get_loc(t.entry_date)) - 1       # the signal bar is the day before the baseline entry
        hit, reason = _try_retest(o, h, l, exit_sig, s, float(level[s]), t.stop, window, cost)
        trade = days = None
        if hit:
            fi, xi, fill, price, r = hit
            trade, days = bt.Trade(symbol, idx[fi], idx[xi], fill, price, t.stop, r), fi - s
        pairs.append(Pair(symbol, idx[s], t, trade, reason, days))
    return pairs


@dataclass(frozen=True)
class Summary:
    signals: int
    filled: int
    base_avg: float
    base_pf: float
    retest_avg_filled: float
    retest_pf: float
    base_avg_filled_only: float      # baseline R of exactly the signals the retest got filled
    base_avg_missed: float           # baseline R of the signals the retest never filled
    per_signal_base: float
    per_signal_retest: float         # unfilled count as 0 R
    diff: float
    t: float


def summarize(pairs: list[Pair]) -> Summary:
    n = len(pairs)
    if n == 0:
        return Summary(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    base = np.array([p.base.r for p in pairs])
    ret = np.array([p.retest.r if p.retest else 0.0 for p in pairs])
    got = np.array([p.retest is not None for p in pairs])
    diff = ret - base
    se = diff.std(ddof=1) / math.sqrt(n) if n > 1 else float("nan")
    t = float(diff.mean() / se) if se and np.isfinite(se) and se > 0 else 0.0
    rs, bs = bt.stats([p.retest for p in pairs if p.retest]), bt.stats([p.base for p in pairs])
    return Summary(
        n, int(got.sum()), bs.avg_r, bs.profit_factor, rs.avg_r, rs.profit_factor,
        float(base[got].mean()) if got.any() else 0.0, float(base[~got].mean()) if (~got).any() else 0.0,
        float(base.mean()), float(ret.mean()), float(diff.mean()), t)


def run_universe(data: dict[str, pd.DataFrame], window: int, cost: float = bt.COST_PER_SIDE) -> list[Pair]:
    out: list[Pair] = []
    for symbol, df in data.items():
        out.extend(retest_pairs(symbol, df, window, cost))
    return sorted(out, key=lambda p: p.signal_date)


def split(pairs: list[Pair]) -> tuple[list[Pair], list[Pair]]:
    return ([p for p in pairs if p.base.entry_date <= bt.IS_END], [p for p in pairs if p.base.entry_date > bt.IS_END])


def verdict(by_window: dict[int, list[Pair]], stress_10: list[Pair]) -> tuple[bool, dict[str, bool]]:
    p10 = by_window[10]
    is_p, oos_p = split(p10)
    checks = {
        "IS Differenz > 0": summarize(is_p).diff > 0,
        "OOS Differenz > 0": summarize(oos_p).diff > 0,
        f"t-Wert gesamt ≥ {MIN_T:g}": summarize(p10).t >= MIN_T,
        "doppelte Kosten Differenz > 0": summarize(stress_10).diff > 0,
        "Fenster 5 und 20 Differenz > 0": all(summarize(by_window[w]).diff > 0 for w in (5, 20)),
    }
    return all(checks.values()), checks


def _line(name: str, s: Summary) -> str:
    return (f"  {name:<12} Signale {s.signals:>4} · gefüllt {s.filled:>4} ({s.filled / s.signals:.0%}) · "
            f"Baseline Ø R {s.base_avg:+.2f} PF {s.base_pf:.2f} · Retest (gefüllt) Ø R {s.retest_avg_filled:+.2f} PF {s.retest_pf:.2f}\n"
            f"  {'':<12} je Signal (ungefüllt = 0 R): Baseline {s.per_signal_base:+.3f} · Retest {s.per_signal_retest:+.3f} · "
            f"Differenz {s.diff:+.3f} (t = {s.t:+.1f})\n"
            f"  {'':<12} gleiche Signale: Baseline {s.base_avg_filled_only:+.2f} R · verpasste Signale: Baseline {s.base_avg_missed:+.2f} R")


def main() -> int:
    from . import market_data as md
    from .weekly_scan import load_universe_config

    data, issues = md.load_universe(list(load_universe_config()), years=12)
    if issues:
        print(md.format_issues(issues))
    print("F3: Einstieg am Open gegen Retest (Limit am Ausbruchslevel), Paarvergleich je Signal\n")
    by_window: dict[int, list[Pair]] = {}
    for w in WINDOWS:
        pairs = run_universe(data, w)
        by_window[w] = pairs
        is_p, oos_p = split(pairs)
        print(f"Fenster {w} Tage, Kosten 0,1 %:")
        for name, part in (("gesamt", pairs), ("IS bis 2021", is_p), ("OOS ab 2022", oos_p)):
            print(_line(name, summarize(part)))
        reasons = pd.Series([p.reason for p in pairs]).value_counts().to_dict()
        print("  Gründe: " + ", ".join(f"{k} {v}" for k, v in reasons.items()))
        fills = [p.days_to_fill for p in pairs if p.days_to_fill]
        if fills:
            print(f"  Tage bis Füllung: Median {np.median(fills):.0f}")
        print()
    stress = run_universe(data, 10, 2 * bt.COST_PER_SIDE)
    print("Fenster 10 Tage, Kosten 0,2 % (Stress):")
    print(_line("gesamt", summarize(stress)))
    ok, checks = verdict(by_window, stress)
    print("\nEntscheidungsregel (vorab festgelegt):")
    for k, v in checks.items():
        print(f"  {'✓' if v else '✗'} {k}")
    print(f"\nRetest {'BESSER als Einstieg am Open' if ok else 'NICHT belegt besser: F3 bleibt beim Einstieg am Open'}")
    print("Hinweis: Survivorship Bias im Universum, kein Portfolio-Limit; der relative Vergleich bleibt aussagekräftig.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
