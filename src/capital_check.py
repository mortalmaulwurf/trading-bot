"""Brauchen wir Zertifikate? Wie viele F3-Signale sind mit ganzen Aktien bei 15 EUR Risiko überhaupt handelbar?

Aufruf: python -m src.capital_check   (oder ./update.sh zert)

Für jeden Trade der F3-Baseline wird die Stückzahl so gerechnet, wie der Bot es tut: Stück = Risiko / (Einstieg − Stop),
abgerundet auf ganze Aktien. Ergebnis je Signal:
  kein ganzes Stück: schon 1 Aktie riskiert am Stop mehr als 15 EUR (typisch bei hohem Kurs)
  zu groß:           die Position bindet mehr als ein Drittel des Kontos (1500 EUR / 3 Positionen)
  handelbar:         sonst
Nur das Kapital wird geprüft, nicht die Kosten (die Kostenfrage klärt ein eigener Schritt).
Annahmen: USD-Kurse werden mit EURUSD 1,16 umgerechnet (Annahme). Die Yahoo-Kurse sind bereinigt, alte Kurse
liegen damit unter dem damaligen echten Kurs; die Quote „kein ganzes Stück" ist für frühe Jahre eher zu niedrig.
Vorab festgelegte Einordnung: Zertifikate sind relevant, wenn mehr als 20 % der Signale nicht handelbar sind;
unter 10 % sind sie höchstens eine Ausnahme für einzelne Werte.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import pandas as pd

from . import backtest as bt

ACCOUNT_EUR = 1500.0
RISK_EUR = 15.0
MAX_POSITIONS = 3
EURUSD = 1.16
RELEVANT_SHARE = 0.20
EXCEPTION_SHARE = 0.10


@dataclass(frozen=True)
class Sizing:
    symbol: str
    date: pd.Timestamp
    price_eur: float
    stop_pct: float          # stop distance in % of the entry
    fractional: float        # shares for exactly the risk
    whole: int
    value_eur: float         # position value with whole shares
    real_risk_eur: float
    status: str              # "handelbar" | "kein ganzes Stück" | "zu groß"


def fx_for(symbol: str) -> float:
    return 1.0 if symbol.endswith(".DE") else EURUSD


def size_trade(symbol: str, date: pd.Timestamp, entry: float, stop: float,
               risk: float = RISK_EUR, account: float = ACCOUNT_EUR, slots: int = MAX_POSITIONS) -> Sizing:
    fx = fx_for(symbol)
    price, per_share = entry / fx, (entry - stop) / fx
    frac = risk / per_share
    whole = int(math.floor(frac))
    value = whole * price
    if whole == 0:
        status = "kein ganzes Stück"
    elif value > account / slots:
        status = "zu groß"
    else:
        status = "handelbar"
    return Sizing(symbol, date, price, (entry - stop) / entry * 100, frac, whole, value, whole * per_share, status)


def size_all(trades: list[bt.Trade]) -> list[Sizing]:
    return [size_trade(t.symbol, t.entry_date, t.entry, t.stop) for t in trades if t.entry > t.stop]


def shares_of(items: list[Sizing], status: str) -> float:
    return sum(1 for s in items if s.status == status) / len(items) if items else 0.0


def verdict(items: list[Sizing]) -> str:
    bad = 1 - shares_of(items, "handelbar")
    if bad > RELEVANT_SHARE:
        return f"{bad:.0%} nicht handelbar: Zertifikate (oder Bruchstücke) sind für F3 relevant."
    if bad < EXCEPTION_SHARE:
        return f"{bad:.0%} nicht handelbar: Zertifikate höchstens als Ausnahme für einzelne teure Werte."
    return f"{bad:.0%} nicht handelbar: Grauzone, Einzelfälle prüfen."


def _line(name: str, items: list[Sizing]) -> str:
    if not items:
        return f"  {name:<14} keine Signale"
    used = [s.real_risk_eur / RISK_EUR for s in items if s.status != "kein ganzes Stück"]
    return (f"  {name:<14} Signale {len(items):>4} · handelbar {shares_of(items, 'handelbar'):.0%} · "
            f"kein ganzes Stück {shares_of(items, 'kein ganzes Stück'):.0%} · zu groß {shares_of(items, 'zu groß'):.0%} · "
            f"Ø genutztes Risiko {sum(used) / len(used):.0%}" if used else
            f"  {name:<14} Signale {len(items):>4} · alle ohne ganzes Stück")


def _eur(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def by_symbol(items: list[Sizing], top: int = 8) -> list[str]:
    groups: dict[str, list[Sizing]] = defaultdict(list)
    for s in items:
        groups[s.symbol].append(s)
    rows = sorted(groups.items(), key=lambda kv: -shares_of(kv[1], "kein ganzes Stück"))
    out = []
    for sym, g in rows[:top]:
        share = shares_of(g, "kein ganzes Stück")
        if share == 0:
            break
        med = sorted(s.price_eur for s in g)[len(g) // 2]
        out.append(f"  {sym:<9} {share:>4.0%} ohne ganzes Stück ({len(g)} Signale, mittlerer Kurs {_eur(med)} €)")
    return out


def main() -> int:
    from . import market_data as md
    from .weekly_scan import load_universe_config

    data, issues = md.load_universe(list(load_universe_config()), years=12)
    if issues:
        print(md.format_issues(issues))
    items = size_all(bt.run_universe(data, bt.f3))
    print(f"F3-Signale gegen Konto {_eur(ACCOUNT_EUR)} €, {RISK_EUR:.0f} € Risiko, {MAX_POSITIONS} Positionen, ganze Aktien\n")
    recent_cut = pd.Timestamp.today().normalize() - pd.DateOffset(years=2)
    slices = (("alle Jahre", items), ("seit 2022", [s for s in items if s.date > bt.IS_END]),
              ("letzte 2 Jahre", [s for s in items if s.date > recent_cut]))
    for name, part in slices:
        print(_line(name, part))
    print("\nWerte mit den meisten Signalen ohne ganzes Stück (alle Jahre):")
    print("\n".join(by_symbol(items)) or "  keine")
    print("\nEinordnung (Regel vorab festgelegt):")
    for name, part in slices[1:]:
        print(f"  {name}: {verdict(part)}")
    print("\nHinweis: Kurse bereinigt, EURUSD 1,16 angenommen. Bruchstück-Aktien oder Zertifikate würden die Quote auf 0 % drücken, "
          "kosten aber mehr; das klärt der Kostenvergleich.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
