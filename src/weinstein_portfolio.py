"""Weinstein breakout as a portfolio: max 3 positions, whole shares, 15 EUR risk (exploratory).

The per-trade test (src/weinstein_backtest.py) missed its pre-set bar narrowly (OOS avg R +0.23 < +0.25), so this
run is NOT a pass/fail test. It only shows what is left in euros with 3 slots, whole shares and fees.
Same engine as the F3 portfolio test (src/portfolio_backtest.py), but on weekly bars:
selection when more signals than free slots: strongest 26-week momentum (vs. 200 random runs), costs A/B/C as there.
Usage: python -m src.weinstein_portfolio [KONTO [RISIKO]]   (./update.sh weinstein-portfolio)
"""
from __future__ import annotations

import sys
from typing import Optional

from . import portfolio_backtest as pb
from .capital_check import ACCOUNT_EUR, MAX_POSITIONS, RISK_EUR
from .weinstein_backtest import SMA_WEEKS, SLOPE_WEEKS, weinstein

MOMENTUM_WEEKS = 26


def main(argv: Optional[list[str]] = None) -> int:
    from . import market_data as md
    from .big_universe import load_big_universe

    args = sys.argv[1:] if argv is None else argv
    account = float(args[0].replace(",", ".")) if args else ACCOUNT_EUR
    risk = float(args[1].replace(",", ".")) if len(args) > 1 else account * RISK_EUR / ACCOUNT_EUR
    loss_limit = account * pb.LOSS_LIMIT_EUR / ACCOUNT_EUR
    sizing = dict(risk=risk, account=account)

    daily, _ = md.load_universe(load_big_universe(), years=12)
    weekly = {s: md.to_weekly(d) for s, d in daily.items()}
    weekly = {s: w for s, w in weekly.items() if len(w) > SMA_WEEKS + SLOPE_WEEKS + 5}
    sd, entries = pb.prepare(weekly, weinstein, MOMENTUM_WEEKS)
    print(f"Weinstein als Portfolio (explorativ): {len(weekly)} Werte, max. {MAX_POSITIONS} Positionen, {risk:.0f} € Risiko, "
          f"ganze Aktien, Konto {account:.0f} €\n")
    variants = (("A: 0,1 % je Seite", dict(cost_pct=pb.COST_PCT, fixed=0.0)),
                ("B: zusätzlich 1 € je Order", dict(cost_pct=pb.COST_PCT, fixed=pb.FIXED_FEE)),
                ("C: 1 € je Order, ab 500 € Volumen frei", dict(cost_pct=pb.COST_PCT, fixed=pb.FIXED_FEE, free_from=pb.FEE_FREE_FROM)))
    runs = {}
    for label, kw in variants:
        res = pb.simulate(sd, entries, "momentum", **kw, **sizing)
        runs[label] = res
        is_t, oos_t = pb.split(res.trades)
        print(f"Auswahl Momentum 26 Wochen, Kosten {label}:")
        for name, part in (("gesamt", res.trades), ("IS bis 2021", is_t), ("OOS ab 2022", oos_t)):
            print(pb._line(name, pb.summarize(part)))
        print(f"  Ø offene Positionen {res.avg_open:.1f} von {MAX_POSITIONS} · übersprungene Signale: "
              + ", ".join(f"{k} {v}" for k, v in res.missed.most_common()))
        print()
    main_b = runs[variants[1][0]].trades
    rnd = pb.random_runs(sd, entries, fixed=pb.FIXED_FEE, **sizing)
    ok_sel, sel_text = pb.selection_verdict(main_b, rnd)
    print(f"Zufällige Auswahl ({pb.RANDOM_RUNS} Läufe), Kosten B: {sel_text}")
    print(f"  Auswahlregel Momentum {'belegt besser als Zufall' if ok_sel else 'NICHT belegt besser als Zufall'}\n")
    stress = pb.simulate(sd, entries, "momentum", cost_pct=2 * pb.COST_PCT, fixed=pb.FIXED_FEE, **sizing).trades
    checks = pb.verdict(main_b, stress)
    print("Zur Orientierung, dieselben Regeln wie beim F3-Portfolio (Kosten B, Stress doppelte Kosten):")
    for k, v in checks.items():
        print(f"  {'✓' if v else '✗'} {k}")
    s = pb.summarize(main_b)
    sc = pb.summarize(runs[variants[2][0]].trades)
    _, oos_b = pb.split(main_b)
    so = pb.summarize(oos_b)
    print(f"\nWeinstein im Portfolio mit 3 Plätzen: {s.per_year:+.0f} € pro Jahr bei {account:.0f} € Konto ({s.per_year / account:+.1%}), "
          f"OOS {so.per_year:+.0f} € pro Jahr ({so.per_year / account:+.1%}), max. Rückgang {s.max_dd:.0f} € "
          f"({s.max_dd / account:.0%} des Kontos, Verlustgrenze {loss_limit:.0f} €)")
    print(f"Mit Gebührenfreiheit ab 500 € (Variante C): {sc.per_year:+.0f} € pro Jahr ({sc.per_year / account:+.1%}), "
          f"max. Rückgang {sc.max_dd:.0f} €")
    print("Hinweis: explorativ (Einzeltest knapp verfehlt), Survivorship Bias, USD mit fixem Kurs 1,16, Wochenbalken "
          "(Stop-Prüfung je Woche), Konto wächst nicht mit, Rückgang nur auf geschlossenen Trades.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
