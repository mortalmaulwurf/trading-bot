"""F3-Ausbruch als Live-Signal: genau die Regel, die den Backtest bestanden hat (backtest.f3).

Einstieg: Schluss über dem Hoch der vorigen 20 Tage und über der 200-Tage-Linie, Kauf zur nächsten
Eröffnung, nur wenn das Modell in dem Wert gerade keine Position hat (wie im Backtest).
Stop: Schluss minus 3 ATR am Signaltag, fest. Ausstieg: Schluss unter dem Tief der vorigen 20 Tage,
Verkauf zur nächsten Eröffnung.

Das „Modell" ist der Backtest bis heute: Er zeigt, welche Positionen die Regel gerade offen hätte
und welche morgen verkauft würden. Dein echtes Depot kennt der Bot nicht.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from . import backtest as bt
from .capital_check import fx_for

BREAKOUT_DAYS = 20
EXIT_DAYS = 20
STOP_ATR = 3.0
SMA_DAYS = 200
RISK_EUR = 15.0


@dataclass(frozen=True)
class F3Signal:
    symbol: str
    name: str
    date: str
    status: str             # "neu" = buy at next open, "offen" = model position, "ausstieg" = sell at next open
    close: float
    breakout: float         # high of the previous 20 days
    exit_level: float       # low of the previous 20 days (close below it = exit)
    sma200: float
    stop: float
    entry: Optional[float]  # model entry price for open positions
    entry_date: Optional[str]
    r_now: Optional[float]  # open result in R (against entry - stop)
    shares: int             # whole shares for 15 EUR risk; 0 = not tradable (skip)
    real_risk: float        # EUR
    position_value: float   # EUR
    currency: str


SKIP_NOTE = "Backtest dieser Signale ohne ganzes Stück: Ø R ≈ 0, Zertifikate kosten mehr, als sie bringen"


def _shares(symbol: str, price: float, stop: float) -> tuple[int, float, float]:
    """Whole shares for 15 EUR risk, real risk and position value in EUR (USD via the assumed EURUSD rate)."""
    fx = fx_for(symbol)
    per = (price - stop) / fx
    if per <= 0:
        return 0, 0.0, 0.0
    n = int(math.floor(RISK_EUR / per))
    return n, round(n * per, 2), round(n * price / fx, 2)


def evaluate(symbol: str, name: str, daily: pd.DataFrame) -> Optional[F3Signal]:
    """Today's F3 status for one symbol: a new entry, an open model position, an exit, or nothing."""
    if len(daily) < SMA_DAYS + BREAKOUT_DAYS:
        return None
    sig = bt.f3(daily)
    state: dict = {}
    bt.simulate(symbol, daily, bt.f3, state=state)
    pos = state.get("open")
    close = float(daily["Close"].iloc[-1])
    breakout = float(daily["High"].iloc[-BREAKOUT_DAYS - 1:-1].max())
    exit_level = float(daily["Low"].iloc[-EXIT_DAYS - 1:-1].min())
    sma200 = float(daily["Close"].iloc[-SMA_DAYS:].mean())
    currency = "EUR" if symbol.endswith(".DE") else "USD"
    date = f"{daily.index[-1]:%Y-%m-%d}"

    if pos is None:
        if not bool(sig.entry.iloc[-1]):
            return None
        stop = float(sig.stop.iloc[-1])
        n, risk, value = _shares(symbol, close, stop)
        return F3Signal(symbol, name, date, "neu", round(close, 2), round(breakout, 2), round(exit_level, 2),
                        round(sma200, 2), round(stop, 2), None, None, None, n, risk, value, currency)

    entry, stop = float(pos["entry"]), float(pos["stop"])
    status = "ausstieg" if bool(sig.exit_close.iloc[-1]) else "offen"
    r_now = (close - entry) / (entry - stop) if entry > stop else 0.0
    n, risk, value = _shares(symbol, entry, stop)
    return F3Signal(symbol, name, date, status, round(close, 2), round(breakout, 2), round(exit_level, 2),
                    round(sma200, 2), round(stop, 2), round(entry, 2), f"{pos['entry_date']:%Y-%m-%d}",
                    round(r_now, 2), n, risk, value, currency)


def f3_scan(data: dict[str, pd.DataFrame], names: dict[str, str]) -> list[F3Signal]:
    out = [s for sym, df in data.items() if (s := evaluate(sym, names.get(sym, sym), df))]
    order = {"neu": 0, "ausstieg": 1, "offen": 2}
    return sorted(out, key=lambda s: (order[s.status], -(s.r_now or 0)))


def _n(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def format_section(signals: list[F3Signal], warn: dict[str, str]) -> list[str]:
    new = [s for s in signals if s.status == "neu"]
    out = [s for s in signals if s.status == "ausstieg"]
    held = [s for s in signals if s.status == "offen"]
    lines = ["📈 *F3-Ausbruch* (Backtest bestanden)", ""]
    if not new:
        lines.append("Heute kein neuer Ausbruch.")
    for s in new:
        if not s.shares:
            per = (s.close - s.stop) / fx_for(s.symbol)
            lines += [f"⚪ *{s.name}* `{s.symbol}` – Ausbruch, aber nicht handelbar: überspringen",
                      f"Schon 1 Aktie riskiert {_n(per)} € am Stop (mehr als 15 €). {SKIP_NOTE}.", ""]
            continue
        size = f"{s.shares} Stück · Risiko {_n(s.real_risk)} € · Wert {_n(s.position_value, 0)} €"
        lines += [
            f"🟢 *{s.name}* `{s.symbol}` – Kauf zur Eröffnung",
            f"Kurs {_n(s.close)} (über 20T-Hoch {_n(s.breakout)})",
            f"Stop {_n(s.stop)} ({_n((s.stop / s.close - 1) * 100, 1)} %) · {size}",
            f"Verkauf, wenn Schluss unter 20T-Tief (heute {_n(s.exit_level)})",
        ]
        if s.symbol in warn:
            lines.append(f"⚠️ {warn[s.symbol]}: Kurs kann über Nacht unter den Stop springen")
        lines.append("")
    if out:
        lines.append("🔴 Verkauf zur Eröffnung (Modell): " + ", ".join(f"{s.name} {_n(s.r_now or 0, 1)} R" for s in out))
    if held:
        lines.append(f"Modell offen ({len(held)}): " + ", ".join(
            f"{s.name} {'+' if (s.r_now or 0) >= 0 else ''}{_n(s.r_now or 0, 1)} R" for s in held))
    return lines
