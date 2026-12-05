"""F3 als Portfolio: höchstens 3 Positionen, ganze Aktien, 15 EUR Risiko, Auswahl bei Signalüberhang.

Aufruf: python -m src.portfolio_backtest [KONTO [RISIKO]]   (oder ./update.sh portfolio [KONTO [RISIKO]])
Beispiel: ./update.sh portfolio 5000 50 prüft, ob F3 nur an der Kontogröße scheitert. Standard: 1500 und 1 % Risiko.
Variante C: 1 EUR je Order, ab 500 EUR Ordervolumen frei (finanzen.net Zero laut Preisverzeichnis, ohne Gewähr).

Das ist der Test, den die Einzel-Backtests offen gelassen haben: Was bleibt von F3, wenn nur 3 Positionen
gleichzeitig laufen dürfen? Alle Werte des Universums werden tageweise gemeinsam simuliert.

Regeln wie im Bot: Einstieg zur nächsten Eröffnung nach dem Signal, Stop = Signal-Schluss − 3 ATR, Ausstieg bei
Schluss unter dem 20-Tage-Tief (Verkauf zur nächsten Eröffnung). Stückzahl = abgerundet 15 EUR / Risiko je Aktie
(USD mit EURUSD 1,16). Signale ohne ganzes Stück und Positionen über 500 EUR (Konto / 3) werden übersprungen.
Das Konto wächst nicht mit (fixe 15 EUR Risiko), damit die Läufe vergleichbar bleiben.

Auswahl, wenn an einem Tag mehr Signale kommen als Plätze frei sind (vorab festgelegt, nicht nachjustiert):
  Hauptregel: stärkstes 126-Tage-Momentum (Schluss am Signaltag gegen Schluss 126 Handelstage davor).
  Vergleich:  zufällige Auswahl, viele Läufe. Die Hauptregel zählt nur, wenn sie über dem 90. Perzentil der
              Zufallsläufe liegt (Summe in EUR) und in IS und OOS mindestens das Zufallsmittel erreicht.
Kosten: Variante A 0,1 % je Seite (wie die anderen Backtests), Variante B zusätzlich 1 EUR je Order (finanzen.net
Zero ab 500 EUR Volumen frei, darunter 1 EUR; bei 150-250 EUR Positionen fällt die Gebühr also meist an).
Bestehensregeln wie bei den Strategien (≥30 Trades, PF ≥ 1,3 / 1,2 bei doppelten Kosten, IS und OOS positiv mit
OOS ≥ halbem IS, positiv ohne besten Trade), gemessen an der Hauptregel mit Variante B.
Einschränkungen: Survivorship Bias im Universum; ein Platz bleibt bei Ausstieg und Einstieg am selben Open nutzbar.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np
import pandas as pd

from . import backtest as bt
from .capital_check import ACCOUNT_EUR, MAX_POSITIONS, RISK_EUR, fx_for

COST_PCT = bt.COST_PER_SIDE
FIXED_FEE = 1.0
FEE_FREE_FROM = 500.0
RANDOM_RUNS = 200
MOMENTUM_DAYS = 126
LOSS_LIMIT_EUR = 150.0


@dataclass(frozen=True)
class PTrade:
    symbol: str
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    shares: int
    pnl_eur: float
    r: float          # result against the real risk of the position (shares x (entry - stop))


@dataclass
class SymData:
    idx: pd.DatetimeIndex
    o: np.ndarray
    l: np.ndarray
    entry_sig: np.ndarray
    stop_sig: np.ndarray
    exit_sig: np.ndarray
    momentum: np.ndarray
    fx: float
    pos: dict = field(default_factory=dict)


@dataclass
class Open:
    symbol: str
    entry_date: pd.Timestamp
    entry: float
    stop: float
    shares: int
    fx: float


@dataclass
class Result:
    trades: list[PTrade]
    missed: Counter
    avg_open: float


def prepare(data: dict[str, pd.DataFrame], strategy: bt.Strategy = bt.f3, momentum_bars: int = MOMENTUM_DAYS,
            ) -> tuple[dict[str, SymData], dict[pd.Timestamp, list[tuple[str, int]]]]:
    sd: dict[str, SymData] = {}
    entries: dict[pd.Timestamp, list[tuple[str, int]]] = defaultdict(list)
    for sym, df in data.items():
        sig = strategy(df)
        mom = (df["Close"] / df["Close"].shift(momentum_bars) - 1).to_numpy()
        d = SymData(df.index, df["Open"].to_numpy(), df["Low"].to_numpy(), sig.entry.to_numpy(), sig.stop.to_numpy(),
                    sig.exit_close.to_numpy(), mom, fx_for(sym), {t: i for i, t in enumerate(df.index)})
        sd[sym] = d
        for i in range(1, len(df)):
            if d.entry_sig[i - 1]:
                entries[df.index[i]].append((sym, i))
    return sd, entries


def _fee(value: float, fixed: float, free_from: Optional[float]) -> float:
    return 0.0 if free_from is not None and value >= free_from else fixed


def _close(p: Open, d: SymData, exit_date: pd.Timestamp, px: float, cost_pct: float, fixed: float,
           free_from: Optional[float] = None) -> PTrade:
    gross = p.shares * (px - p.entry) / p.fx
    costs = (cost_pct * p.shares * (p.entry + px) / p.fx
             + _fee(p.shares * p.entry / p.fx, fixed, free_from) + _fee(p.shares * px / p.fx, fixed, free_from))
    risk = p.shares * (p.entry - p.stop) / p.fx
    pnl = gross - costs
    return PTrade(p.symbol, p.entry_date, exit_date, p.shares, pnl, pnl / risk)


def simulate(
    sd: dict[str, SymData], entries: dict[pd.Timestamp, list[tuple[str, int]]], rule: str = "momentum",
    max_pos: int = MAX_POSITIONS, cost_pct: float = COST_PCT, fixed: float = 0.0, seed: int = 0,
    risk: float = RISK_EUR, account: float = ACCOUNT_EUR, free_from: Optional[float] = None,
) -> Result:
    rng = np.random.default_rng(seed)
    dates = sorted(set().union(*[d.idx for d in sd.values()])) if sd else []
    cap = account / MAX_POSITIONS
    open_: dict[str, Open] = {}
    trades: list[PTrade] = []
    missed: Counter = Counter()
    occupancy = 0
    for day in dates:
        for sym, p in list(open_.items()):                       # exits first: the slot is free for today's entries
            d = sd[sym]
            i = d.pos.get(day)
            if i is None:
                continue
            if d.o[i] <= p.stop:
                px = d.o[i]
            elif d.l[i] <= p.stop:
                px = p.stop
            elif d.exit_sig[i - 1]:
                px = d.o[i]
            else:
                continue
            trades.append(_close(p, d, day, px, cost_pct, fixed, free_from))
            del open_[sym]
        free = max_pos - len(open_)
        cands: list[tuple[float, str, int, float, int]] = []
        for sym, i in entries.get(day, ()):
            if sym in open_:
                continue
            d = sd[sym]
            stop, entry = d.stop_sig[i - 1], d.o[i]
            if not np.isfinite(stop) or entry <= stop:
                continue
            shares = int(math.floor(risk / ((entry - stop) / d.fx)))
            if shares < 1:
                missed["nicht handelbar (kein ganzes Stück)"] += 1
            elif shares * entry / d.fx > cap:
                missed[f"zu groß (> {cap:.0f} EUR)"] += 1
            else:
                m = d.momentum[i - 1]
                cands.append((float(m) if np.isfinite(m) else -np.inf, sym, i, float(stop), shares))
        if len(cands) > free:
            missed["Plätze voll"] += len(cands) - max(free, 0)
        if free > 0 and cands:
            if rule == "momentum":
                cands.sort(key=lambda c: (-c[0], c[1]))
            else:
                cands = [cands[k] for k in rng.permutation(len(cands))]
            for _, sym, i, stop, shares in cands[:free]:
                d = sd[sym]
                p = Open(sym, day, float(d.o[i]), stop, shares, d.fx)
                if d.l[i] <= stop:                                # stopped out on the entry day
                    trades.append(_close(p, d, day, stop, cost_pct, fixed, free_from))
                else:
                    open_[sym] = p
        occupancy += len(open_)
    n_days = max(len(dates), 1)
    return Result(sorted(trades, key=lambda t: t.exit_date), missed, occupancy / n_days)


@dataclass(frozen=True)
class Summary:
    n: int
    total: float
    per_trade: float
    avg_r: float
    pf: float
    win: float
    max_dd: float
    per_year: float
    avg_r_without_best: float


def summarize(trades: list[PTrade]) -> Summary:
    if not trades:
        return Summary(0, 0, 0, 0, 0, 0, 0, 0, 0)
    pnl = np.array([t.pnl_eur for t in trades])
    r = np.array([t.r for t in trades])
    wins, losses = pnl[pnl > 0].sum(), -pnl[pnl < 0].sum()
    pf = float("inf") if losses == 0 and wins > 0 else (wins / losses if losses > 0 else 0.0)
    eq = np.cumsum(pnl)
    dd = float((np.maximum.accumulate(np.maximum(eq, 0)) - eq).max())
    years = max((trades[-1].exit_date - trades[0].entry_date).days / 365.25, 1e-9)
    return Summary(len(trades), float(pnl.sum()), float(pnl.mean()), float(r.mean()), float(pf), float((pnl > 0).mean()),
                   dd, float(pnl.sum() / years), float(np.delete(r, r.argmax()).mean()) if r.size > 1 else 0.0)


def split(trades: list[PTrade]) -> tuple[list[PTrade], list[PTrade]]:
    return [t for t in trades if t.entry_date <= bt.IS_END], [t for t in trades if t.entry_date > bt.IS_END]


def random_runs(sd, entries, runs: int = RANDOM_RUNS, **kw) -> list[list[PTrade]]:
    return [simulate(sd, entries, "random", seed=s, **kw).trades for s in range(runs)]


def verdict(main_b: list[PTrade], main_stress: list[PTrade]) -> dict[str, bool]:
    s, s2 = summarize(main_b), summarize(main_stress)
    is_t, oos_t = split(main_b)
    is_s, oos_s = summarize(is_t), summarize(oos_t)
    return {
        "min_30_trades": s.n >= bt.MIN_TRADES,
        "pf_1_3_and_1_2_at_double_cost": s.pf >= bt.MIN_PF and s2.pf >= bt.MIN_PF_DOUBLE_COST,
        "is_oos_positive_oos_half_of_is": is_s.n > 0 and oos_s.n > 0 and is_s.per_trade > 0 and oos_s.per_trade > 0
        and oos_s.per_trade >= bt.MIN_OOS_SHARE_OF_IS * is_s.per_trade,
        "positive_without_best_trade": s.avg_r_without_best > 0,
    }


def selection_verdict(main: list[PTrade], rnd: list[list[PTrade]]) -> tuple[bool, str]:
    """The momentum rule counts only above the 90th percentile of the random runs (total EUR) and in IS and OOS."""
    if not rnd:
        return False, "keine Zufallsläufe"
    totals = np.array([summarize(t).total for t in rnd])
    m_tot = summarize(main).total
    pct = float((totals < m_tot).mean() * 100)
    is_m, oos_m = (summarize(x).total for x in split(main))
    is_r = float(np.mean([summarize(split(t)[0]).total for t in rnd]))
    oos_r = float(np.mean([summarize(split(t)[1]).total for t in rnd]))
    ok = pct >= 90 and is_m >= is_r and oos_m >= oos_r
    return ok, (f"Summe {m_tot:+.0f} € gegen Zufall Ø {totals.mean():+.0f} € (Spanne {np.percentile(totals, 5):+.0f} bis "
                f"{np.percentile(totals, 95):+.0f}), Perzentil {pct:.0f} · IS {is_m:+.0f} gegen {is_r:+.0f} · OOS {oos_m:+.0f} gegen {oos_r:+.0f}")


def _line(name: str, s: Summary) -> str:
    return (f"  {name:<12} Trades {s.n:>4} · Summe {s.total:+8.0f} € · Ø {s.per_trade:+5.2f} €/Trade · Ø R {s.avg_r:+.2f} · "
            f"PF {s.pf:.2f} · Treffer {s.win:.0%} · max. Rückgang {s.max_dd:.0f} € · {s.per_year:+.0f} €/Jahr")


def main(argv: Optional[list[str]] = None) -> int:
    """python -m src.portfolio_backtest [KONTO [RISIKO]]  (Standard 1500 und 1 % des Kontos)"""
    import sys

    from . import market_data as md
    from .weekly_scan import load_universe_config

    args = sys.argv[1:] if argv is None else argv
    account = float(args[0].replace(",", ".")) if args else ACCOUNT_EUR
    risk = float(args[1].replace(",", ".")) if len(args) > 1 else account * RISK_EUR / ACCOUNT_EUR
    loss_limit = account * LOSS_LIMIT_EUR / ACCOUNT_EUR
    sizing = dict(risk=risk, account=account)

    data, issues = md.load_universe(list(load_universe_config()), years=12)
    if issues:
        print(md.format_issues(issues))
    sd, entries = prepare(data)
    print(f"F3 als Portfolio: max. {MAX_POSITIONS} Positionen, {risk:.0f} € Risiko, ganze Aktien, Konto {account:.0f} €\n")
    variants = (("A: 0,1 % je Seite", dict(cost_pct=COST_PCT, fixed=0.0)),
                ("B: zusätzlich 1 € je Order", dict(cost_pct=COST_PCT, fixed=FIXED_FEE)),
                ("C: 1 € je Order, ab 500 € Volumen frei", dict(cost_pct=COST_PCT, fixed=FIXED_FEE, free_from=FEE_FREE_FROM)))
    main_runs = {}
    for label, kw in variants:
        res = simulate(sd, entries, "momentum", **kw, **sizing)
        main_runs[label] = res
        is_t, oos_t = split(res.trades)
        print(f"Auswahl Momentum 126 Tage, Kosten {label}:")
        for name, part in (("gesamt", res.trades), ("IS bis 2021", is_t), ("OOS ab 2022", oos_t)):
            print(_line(name, summarize(part)))
        print(f"  Ø offene Positionen {res.avg_open:.1f} von {MAX_POSITIONS} · übersprungene Signale: "
              + ", ".join(f"{k} {v}" for k, v in res.missed.most_common()))
        print()
    b_label = variants[1][0]
    main_b = main_runs[b_label].trades
    rnd = random_runs(sd, entries, fixed=FIXED_FEE, **sizing)
    ok_sel, sel_text = selection_verdict(main_b, rnd)
    print(f"Zufällige Auswahl ({RANDOM_RUNS} Läufe), Kosten B: {sel_text}")
    print(f"  Auswahlregel Momentum {'belegt besser als Zufall' if ok_sel else 'NICHT belegt besser als Zufall'}\n")
    stress = simulate(sd, entries, "momentum", cost_pct=2 * COST_PCT, fixed=FIXED_FEE, **sizing).trades
    print("Bestehensregeln (Hauptregel, Kosten B, Stress mit doppelten Kosten):")
    checks = verdict(main_b, stress)
    for k, v in checks.items():
        print(f"  {'✓' if v else '✗'} {k}")
    s = summarize(main_b)
    sc = summarize(main_runs[variants[2][0]].trades)
    print(f"\nF3 im Portfolio mit 3 Plätzen: {'BESTANDEN' if all(checks.values()) else 'DURCHGEFALLEN'} · "
          f"{s.per_year:+.0f} € pro Jahr bei {account:.0f} € Konto ({s.per_year / account:+.1%}), max. Rückgang {s.max_dd:.0f} € "
          f"({s.max_dd / account:.0%} des Kontos, Verlustgrenze {loss_limit:.0f} €)")
    print(f"Mit Gebührenfreiheit ab 500 € (Variante C): {sc.per_year:+.0f} € pro Jahr ({sc.per_year / account:+.1%}), "
          f"max. Rückgang {sc.max_dd:.0f} €")
    print("Hinweis: Survivorship Bias im Universum, USD mit fixem Kurs 1,16, Konto wächst nicht mit.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
