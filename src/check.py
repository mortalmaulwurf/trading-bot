"""Einzelabfrage: eine beliebige Aktie nach F3 und Dip prüfen, ohne dass sie im Universum stehen muss.

Befehl:  python -m src.check SAP.DE RWE.DE      (oder ./update.sh check SAP.DE)
Dashboard: Suchfeld oben, ruft denselben Code über /api/check auf.

Es gelten genau die Regeln der Abendläufe (f3_scan, dip_scan). Die Backtest-Kennzahlen gelten nur
für das getestete Universum, nicht für jeden eingegebenen Wert.
"""
from __future__ import annotations

import datetime as dt
import logging
import re
import sys
from dataclasses import asdict
from typing import Any, Callable, Optional

import pandas as pd

from . import dip_scan as dip
from . import earnings as earn
from . import f3_scan
from . import market_data as md
from .dashboard_data import _chart, currency_for, position_size
from .weekly_scan import DEFAULT_BENCHMARK, MIN_WEEKS, benchmark_for, load_universe_config, scan
from .zones import compute_zones

logger = logging.getLogger(__name__)

SYMBOL_RE = re.compile(r"^[A-Za-z0-9.\-^]{1,20}$")
MIN_DAYS = f3_scan.SMA_DAYS + f3_scan.BREAKOUT_DAYS
STAGE_LABEL = {1: "Phase 1 (Boden)", 2: "Phase 2 (Aufwärtstrend)", 3: "Phase 3 (Top)", 4: "Phase 4 (Abwärtstrend)"}

Loader = Callable[[list[str]], tuple[dict[str, pd.DataFrame], list[md.DataIssue]]]


class CheckError(ValueError):
    """The symbol cannot be checked (bad format, no data, too little history). The message is for the user."""


def normalize_symbol(raw: str) -> str:
    symbol = (raw or "").strip().upper()
    if not SYMBOL_RE.match(symbol):
        raise CheckError("Ungültiges Kürzel. Erlaubt: Buchstaben, Zahlen, Punkt, Bindestrich, z. B. SAP.DE oder TSLA.")
    return symbol


def _check(label: str, ok: Optional[bool], value: str) -> dict[str, Any]:
    """ok=None means: not evaluated because an earlier rule already failed."""
    return {"label": label, "ok": ok, "value": value}


def _n(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _f3_part(sig: Optional[f3_scan.F3Signal], daily: pd.DataFrame, currency: str) -> dict[str, Any]:
    close = float(daily["Close"].iloc[-1])
    breakout = float(daily["High"].iloc[-f3_scan.BREAKOUT_DAYS - 1:-1].max())
    sma200 = float(daily["Close"].iloc[-f3_scan.SMA_DAYS:].mean())
    checks = [
        _check("Schluss über 20-Tage-Hoch", close > breakout, f"{_n(close)} gegen {_n(breakout)}"),
        _check("Schluss über 200-Tage-Linie", close > sma200, f"{_n(close)} gegen {_n(sma200)}"),
    ]
    if sig is None:
        missing = [c["label"] for c in checks if not c["ok"]]
        return {"status": "keins", "signal": None, "checks": checks,
                "text": "Kein F3-Signal: " + " und ".join(m.replace("Schluss über", "Schluss nicht über") for m in missing) + "."}
    text = {"neu": "Neuer Ausbruch: Kauf zur nächsten Eröffnung.",
            "offen": "Das Modell hätte hier eine offene Position (Ausbruch früher, Stop und Ausstieg gelten weiter).",
            "ausstieg": "Das Modell würde zur nächsten Eröffnung verkaufen (Schluss unter 20-Tage-Tief)."}[sig.status]
    return {"status": sig.status, "signal": asdict(sig), "checks": checks, "text": text}


def _dip_part(symbol: str, name: str, daily: pd.DataFrame, gate_ok: bool, gate_value: str) -> dict[str, Any]:
    close = float(daily["Close"].iloc[-1])
    high20 = float(daily["High"].iloc[-dip.HIGH_LOOKBACK:].max())
    dip_pct = (1 - close / high20) * 100
    cand, stage = dip.evaluate_symbol(symbol, name, daily)
    zones = compute_zones(daily)
    zone = dip.support_zone(zones)
    reached = {"dip": 0, "zone": 1, "crv": 2, "ok": 3}[stage]  # rules passed after the trend gate
    rules = dip.RULES
    checks = [
        _check("Phase 2 und relative Stärke > 0", gate_ok, gate_value),
        _check(f"Rücksetzer ≥ {_n(rules.dip_min_pct, 0)} % unter 20-Tage-Hoch", reached >= 1, f"{_n(dip_pct, 1)} %"),
        _check(f"Boden-Zone höchstens {_n(rules.zone_tol_pct, 1)} % unter Kurs",
               (zone is not None) if reached >= 1 else None,
               f"{zone.name} {_n(zone.price)}" if zone else "keine" if reached >= 1 else "–"),
        _check(f"CRV ≥ {_n(rules.min_crv, 0)}", (reached >= 3) if reached >= 2 else None,
               _n(cand.crv, 1) if cand else "–"),
    ]
    if stage == "ok" and gate_ok:
        text = "Alle Dip-Regeln erfüllt. Nur zur Beobachtung: Der Backtest der Regel ist durchgefallen."
    elif stage == "ok":
        text = "Dip-Regeln erfüllt, aber der Trend-Filter (Phase 2 + RS) fehlt: kein Kandidat."
    elif stage == "crv":
        text = "Knapp verfehlt: nur das Chance-Risiko-Verhältnis ist zu klein."
    else:
        text = "Kein Dip-Setup."
    out: dict[str, Any] = {"stage": stage, "gate": gate_ok, "candidate": None, "checks": checks, "text": text}
    if cand and gate_ok:
        shares, real_risk = position_size(cand.close, cand.stop)
        out["candidate"] = {**asdict(cand), "shares": shares, "real_risk": real_risk, "status": "kandidat" if stage == "ok" else "knapp",
                            "currency": currency_for(symbol)}
    return out


def check_symbol(
    raw_symbol: str,
    *,
    loader: Loader = md.load_universe,
    today: Optional[dt.date] = None,
    earnings_fn: Callable[..., dict[str, Optional[dt.date]]] = earn.next_earnings,
    with_chart: bool = False,
    universe: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    symbol = normalize_symbol(raw_symbol)
    if universe is None:
        try:
            universe = load_universe_config()
        except (OSError, ValueError):
            universe = {}
    name = universe.get(symbol, symbol)
    bench = benchmark_for(symbol)
    wanted = [symbol] if bench == symbol else [symbol, bench]
    data, issues = loader(wanted)
    if symbol not in data:
        why = "; ".join(i.message for i in issues if i.symbol == symbol) or "keine Daten"
        raise CheckError(f"{symbol}: keine Kursdaten ({why}). Kürzel wie bei Yahoo Finance verwenden, z. B. SAP.DE oder TSLA.")
    data = {s: md.drop_unfinished_bar(s, df) for s, df in data.items()}
    daily = data[symbol]
    if len(daily) < MIN_DAYS:
        raise CheckError(f"{symbol}: nur {len(daily)} Handelstage Historie, mindestens {MIN_DAYS} nötig (200-Tage-Linie).")
    as_of = daily.index[-1].date()

    rows = [r for r in scan({s: data[s] for s in wanted if s in data}, {symbol: name}, as_of) if r.symbol == symbol]
    if not rows:
        raise CheckError(f"{symbol}: zu wenig Wochenkerzen (mindestens {MIN_WEEKS}) für die Trend-Phase.")
    row = rows[0]
    note_issues = [f"{i.symbol}: {i.message}" for i in issues]
    if row.rs is None:
        note_issues.append(f"Relative Stärke nicht berechenbar (Vergleichswert {row.benchmark} fehlt oder ist der Wert selbst).")
    gate_value = f"{STAGE_LABEL[row.stage]}, RS " + ("–" if row.rs is None else f"{row.rs * 100:+.1f} %".replace(".", ",")) + f" vs {row.benchmark}"

    currency = currency_for(symbol)
    f3 = _f3_part(f3_scan.evaluate(symbol, name, daily), daily, currency)
    dip_res = _dip_part(symbol, name, daily, row.candidate, gate_value)

    cal_today = today or dt.date.today()
    report = earnings_fn([symbol], cal_today).get(symbol)
    result: dict[str, Any] = {
        "symbol": symbol, "name": name, "date": f"{as_of:%Y-%m-%d}", "close": round(float(daily["Close"].iloc[-1]), 2),
        "currency": currency, "in_universe": symbol in universe, "issues": note_issues,
        "stage": row.stage, "stage_label": STAGE_LABEL[row.stage], "rs": row.rs, "benchmark": row.benchmark,
        "sma30": row.sma30, "trend_ok": row.candidate,
        "dip_pct": round((1 - float(daily["Close"].iloc[-1]) / float(daily["High"].iloc[-dip.HIGH_LOOKBACK:].max())) * 100, 1),
        "earnings": report.isoformat() if report else None, "earnings_warning": earn.warning(report, cal_today),
        "f3": f3, "dip": dip_res,
    }
    if with_chart:
        result.update(_chart(daily))
    return result


def _mark(ok: Optional[bool]) -> str:
    return "–" if ok is None else "✅" if ok else "❌"


def format_text(res: dict[str, Any]) -> str:
    cur = "€" if res["currency"] == "EUR" else "$"
    lines = [f"{res['name']} ({res['symbol']}) · Stand {res['date']} · Schluss {_n(res['close'])} {cur}", ""]
    if not res["in_universe"]:
        lines += ["Hinweis: nicht im Universum. Die Backtest-Zahlen gelten für das getestete Universum, hier nicht belegt.", ""]
    f3 = res["f3"]
    lines.append(f"F3-Ausbruch (Backtest bestanden): {f3['text']}")
    for c in f3["checks"]:
        lines.append(f"  {_mark(c['ok'])} {c['label']}: {c['value']}")
    s = f3["signal"]
    if s:
        size = (f"{s['shares']} Stück, Risiko {_n(s['real_risk'])} €" if s["shares"]
                else f"nicht handelbar, überspringen: mit 15 € Risiko nicht mal 1 Stück. {f3_scan.SKIP_NOTE}")
        lines.append(f"  Stop {_n(s['stop'])} ({_n((s['stop'] / s['close'] - 1) * 100, 1)} %) · {size}")
        lines.append(f"  Ausstieg bei Schluss unter {_n(s['exit_level'])}")
        if s["entry"]:
            lines.append(f"  Modell-Einstieg {_n(s['entry'])} am {s['entry_date']}, aktuell {_n(s['r_now'], 1)} R")
    lines += ["", f"Dip (nur Beobachtung): {res['dip']['text']}"]
    for c in res["dip"]["checks"]:
        lines.append(f"  {_mark(c['ok'])} {c['label']}: {c['value']}")
    cand = res["dip"]["candidate"]
    if cand:
        lines.append(f"  Stop {_n(cand['stop'])} · Ziel {_n(cand['target'])} ({cand['target_name']}) · CRV {_n(cand['crv'], 1)}")
    if res["earnings_warning"]:
        lines += ["", f"⚠️ {res['earnings_warning']}: Kurs kann über Nacht unter den Stop springen."]
    elif res["earnings"]:
        lines += ["", f"Nächste Zahlen: {dt.date.fromisoformat(res['earnings']):%d.%m.%Y}"]
    lines += [f"⚠️ {i}" for i in res["issues"]]
    lines += ["", "Keine Anlageberatung."]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if not argv:
        print("Aufruf: python -m src.check SYMBOL [SYMBOL ...]   (z. B. SAP.DE RWE.DE TSLA)", file=sys.stderr)
        return 2
    code = 0
    for i, raw in enumerate(argv):
        if i:
            print("\n" + "-" * 40 + "\n")
        try:
            print(format_text(check_symbol(raw)))
        except CheckError as exc:
            print(f"{raw}: {exc}")
            code = 1
    return code


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.exit(main(sys.argv[1:]))
