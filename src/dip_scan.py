"""Dip-Liste (Weg 2): Rücksetzer in Phase-2-Werten nahe einer Preiszone.

Ausführung: python -m src.dip_scan  (abends nach Börsenschluss)

Alle Schwellen sind vor dem ersten Lauf festgelegt und werden nicht nachjustiert.
Filterkette (jede Stufe wird gezählt, damit sichtbar bleibt, wo Kandidaten ausfallen):
  1. Phase 2 und relative Stärke > 0 (Wochen-Scan)
  2. Kurs mindestens DIP_MIN_PCT unter dem 20-Tage-Hoch
  3. Eine Zone liegt auf oder unter dem Kurs, höchstens ZONE_TOL_PCT tiefer (Boden, keine Decke)
  4. CRV bis zur ersten Zone über dem Kurs mindestens MIN_CRV
Die Liste ist ein Hinweis zur manuellen Prüfung. Es werden keine Orders erzeugt.
Werte, die nur am CRV scheitern, erscheinen als „Knapp verfehlt" (nur Info, nicht im Journal).
Jeder Kandidat landet im Journal (data/dip_journal.csv); Entscheidung und Grund trägt
der Nutzer von Hand ein, um später zu messen, ob das eigene Auge die Regel schlägt.
"""
from __future__ import annotations

import csv
import datetime as dt
import logging
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from . import market_data as md
from .config import get_telegram_credentials
from .notifier import send_telegram_message
from .weekly_scan import DEFAULT_BENCHMARK, benchmark_for, load_universe_config, scan
from .zones import Level, Zones, compute_zones

logger = logging.getLogger(__name__)

HIGH_LOOKBACK = 20      # Handelstage für das Referenzhoch
DIP_MIN_PCT = 5.0       # Mindestabstand zum 20-Tage-Hoch in %
ZONE_TOL_PCT = 1.5      # maximaler Abstand zur nächsten Zone in %
MIN_CRV = 2.0
STOP_LOOKBACK = 5       # Stop unter dem Tief der letzten 5 Tage ...
ATR_PERIOD = 14
TARGET_MIN_ATR = 1.0    # Zonen näher als 1 ATR über Kurs/Stützzone zählen nicht als Ziel
STOP_ATR_BUFFER = 0.5   # ... und unter der Zone, jeweils minus 0,5 ATR



@dataclass(frozen=True)
class DipRules:
    """The fixed rule set; the backtest varies single fields for the plateau check only."""
    dip_min_pct: float = DIP_MIN_PCT
    zone_tol_pct: float = ZONE_TOL_PCT
    min_crv: float = MIN_CRV
    target_min_atr: float = TARGET_MIN_ATR
    stop_atr_buffer: float = STOP_ATR_BUFFER


RULES = DipRules()

JOURNAL_PATH = Path(__file__).resolve().parent.parent / "data" / "dip_journal.csv"


@dataclass(frozen=True)
class DipCandidate:
    date: str
    symbol: str
    name: str
    close: float
    high20: float
    dip_pct: float
    zone: str
    zone_price: float
    zone_dist_pct: float
    stop: float
    target_name: str
    target: float
    crv: float


@dataclass(frozen=True)
class DipResult:
    candidates: list[DipCandidate]
    funnel: dict[str, int]
    near_misses: tuple[DipCandidate, ...] = ()  # all rules met except the minimum CRV


def atr(daily: pd.DataFrame, period: int = ATR_PERIOD) -> float:
    prev_close = daily["Close"].shift()
    tr = pd.concat(
        [daily["High"] - daily["Low"], (daily["High"] - prev_close).abs(), (daily["Low"] - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return float(tr.iloc[-period:].mean())


def support_zone(zones: Zones, tol_pct: float = ZONE_TOL_PCT) -> Optional[Level]:
    """Highest level at or below the close, at most ZONE_TOL_PCT lower.

    A level above the close is resistance (price already fell through it), never support.
    """
    floor = zones.close * (1 - tol_pct / 100)
    below = [l for l in zones.levels if floor <= l.price <= zones.close]
    return max(below, key=lambda l: l.price) if below else None


def evaluate_symbol(
    symbol: str,
    name: str,
    daily: pd.DataFrame,
    rules: DipRules = RULES,
    zones_fn: Callable[[pd.DataFrame], Zones] = None,  # type: ignore[assignment]
) -> tuple[Optional[DipCandidate], str]:
    """Return (candidate, stage). Stage is 'dip' | 'zone' | 'crv' | 'ok'.

    The candidate is None for 'dip' and 'zone'; for 'crv' it is filled (a near miss), for 'ok' it is a hit.
    """
    close = float(daily["Close"].iloc[-1])
    high20 = float(daily["High"].iloc[-HIGH_LOOKBACK:].max())
    dip_pct = (1 - close / high20) * 100
    if dip_pct < rules.dip_min_pct:
        return None, "dip"

    zones = (zones_fn or compute_zones)(daily)
    zone = support_zone(zones, rules.zone_tol_pct)
    if zone is None:
        return None, "zone"

    # Target = first level more than TARGET_MIN_ATR above both close and support zone; levels closer than
    # that belong to the same cluster as the entry zone and are not a real target.
    day_atr = atr(daily)
    ref = close + rules.target_min_atr * day_atr
    above = sorted((l for l in zones.levels if l.price > ref), key=lambda l: l.price)
    if above:
        target_name, target = above[0].name, above[0].price
    else:
        target_name, target = "20-Tage-Hoch", high20
    low = float(daily["Low"].iloc[-STOP_LOOKBACK:].min())
    stop = min(low, zone.price) - rules.stop_atr_buffer * day_atr
    risk = close - stop
    crv = (target - close) / risk if risk > 0 else 0.0
    cand = DipCandidate(
        date=f"{daily.index[-1]:%Y-%m-%d}", symbol=symbol, name=name, close=round(close, 2),
        high20=round(high20, 2), dip_pct=round(dip_pct, 1), zone=zone.name,
        zone_price=round(zone.price, 2), zone_dist_pct=round((zone.price / close - 1) * 100, 1),
        stop=round(stop, 2), target_name=target_name, target=round(target, 2), crv=round(crv, 1),
    )
    return cand, ("ok" if crv >= rules.min_crv else "crv")


def dip_scan(
    data: dict[str, pd.DataFrame], names: dict[str, str], today: Optional[dt.date] = None
) -> DipResult:
    today = today or dt.date.today()
    rows = scan(data, names, today)
    funnel = {"Universum": len(rows), "Phase 2 + RS": 0, "Rücksetzer": 0, "am Boden": 0, "CRV ≥ 2": 0}
    candidates: list[DipCandidate] = []
    near: list[DipCandidate] = []
    for row in rows:
        if not row.candidate:
            continue
        funnel["Phase 2 + RS"] += 1
        daily = data[row.symbol]
        daily = daily[daily.index <= pd.Timestamp(today)]
        try:
            cand, stage = evaluate_symbol(row.symbol, row.name, daily)
        except ValueError as exc:
            logger.warning("%s: %s", row.symbol, exc)
            continue
        passed = {"dip": 0, "zone": 1, "crv": 2, "ok": 3}[stage]
        for i, key in enumerate(("Rücksetzer", "am Boden", "CRV ≥ 2")):
            if passed > i:
                funnel[key] += 1
        if cand and stage == "ok":
            candidates.append(cand)
        elif cand and stage == "crv":
            near.append(cand)
    candidates.sort(key=lambda c: -c.crv)
    near.sort(key=lambda c: -c.crv)
    return DipResult(candidates, funnel, tuple(near))


def _n(x: float, digits: int = 2) -> str:
    """German number format: 1234.5 -> 1234,50."""
    return f"{x:.{digits}f}".replace(".", ",")


def _pct(a: float, b: float) -> str:
    return f"{(a / b - 1) * 100:+.1f} %".replace(".", ",")


def format_message(
    result: DipResult, issues: list[md.DataIssue], today: dt.date, earnings_warn: Optional[dict[str, str]] = None
) -> str:
    warn = earnings_warn or {}
    c = result.candidates
    lines = [f"📉 *Dip-Liste {today:%d.%m.%Y}*", ""]
    if not c:
        lines.append("Heute kein Wert, der alle Regeln erfüllt.")
    for x in c:
        lines += [
            f"🟢 *{x.name}* `{x.symbol}` – CRV {_n(x.crv, 1)}",
            f"Kurs {_n(x.close)} ({_n(x.dip_pct, 1)} % unter Hoch)",
            f"Boden {_n(x.zone_price)} ({x.zone})",
            f"Stop {_n(x.stop)} ({_pct(x.stop, x.close)})",
            f"Ziel {_n(x.target)} ({_pct(x.target, x.close)}, {x.target_name})",
        ]
        if x.symbol in warn:
            lines.append(f"⚠️ {warn[x.symbol]}: Kurs kann über Nacht unter den Stop springen")
        lines.append("")
    if result.near_misses:
        lines.append("Knapp verfehlt: " + ", ".join(f"{x.name} {_n(x.crv, 1)}" for x in result.near_misses))
    f = list(result.funnel.values())
    if len(f) == 5:
        lines.append(f"Trichter: {f[0]} Werte → {f[1]} im Trend → {f[2]} im Rücksetzer → "
                     f"{f[3]} am Boden → {f[4]} mit CRV ≥ {MIN_CRV:.0f}")
    problems = md.format_issues(issues).replace("_", " ")
    if problems:
        lines.append(problems)
    lines.append("_Keine Anlageberatung. Im Chart prüfen, dann im Journal eintragen._")
    return "\n".join(lines)


JOURNAL_COLUMNS = [f.name for f in fields(DipCandidate)] + ["decision", "reason"]
JOURNAL_DELIMITER = ";"  # German Excel/LibreOffice open this directly; numbers use decimal comma


def _migrate_legacy_journal(path: Path) -> None:
    """Rewrite a journal from the first version (comma separated, decimal point) in the current format."""
    if not path.exists() or path.stat().st_size == 0:
        return
    with open(path, newline="", encoding="utf-8-sig") as f:
        header = f.readline()
    if JOURNAL_DELIMITER in header or "," not in header:
        return
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter=","))
    numeric = {fl.name for fl in fields(DipCandidate) if fl.type in ("float", float)}
    for r in rows:
        for k in numeric & r.keys():
            r[k] = (r[k] or "").replace(".", ",")
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=JOURNAL_COLUMNS, delimiter=JOURNAL_DELIMITER, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
    logger.info("Journal ins neue Format umgestellt (%d Zeilen)", len(rows))


def append_journal(candidates: list[DipCandidate], path: Path = JOURNAL_PATH) -> int:
    """Append new (date, symbol) rows; existing rows and manual entries stay untouched."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _migrate_legacy_journal(path)
    existing: set[tuple[str, str]] = set()
    if path.exists():
        with open(path, newline="", encoding="utf-8-sig") as f:
            existing = {(r["date"], r["symbol"]) for r in csv.DictReader(f, delimiter=JOURNAL_DELIMITER)}
    new = [c for c in candidates if (c.date, c.symbol) not in existing]
    write_header = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8-sig" if write_header else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=JOURNAL_COLUMNS, delimiter=JOURNAL_DELIMITER)
        if write_header:
            w.writeheader()
        for c in new:
            row = {k: (str(v).replace(".", ",") if isinstance(v, float) else v) for k, v in asdict(c).items()}
            w.writerow({**row, "decision": "", "reason": ""})
    return len(new)


DECISIONS = ("", "genommen", "verworfen", "regelfehler")
MAX_REASON_LEN = 300


def read_journal(path: Path = JOURNAL_PATH) -> list[dict[str, str]]:
    _migrate_legacy_journal(path)
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=JOURNAL_DELIMITER))


def set_decision(date: str, symbol: str, decision: str, reason: str, path: Path = JOURNAL_PATH) -> bool:
    """Set decision and reason of one row. Returns False if the row does not exist."""
    if decision not in DECISIONS:
        raise ValueError(f"Ungültige Entscheidung: {decision!r}")
    reason = " ".join(reason.split())[:MAX_REASON_LEN]  # one line, bounded length
    rows = read_journal(path)
    hit = False
    for r in rows:
        if r["date"] == date and r["symbol"] == symbol:
            r["decision"], r["reason"] = decision, reason
            hit = True
    if not hit:
        return False
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=JOURNAL_COLUMNS, delimiter=JOURNAL_DELIMITER, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
    return True


def run() -> int:
    today = dt.date.today()
    names = load_universe_config()
    symbols = list(names)
    for bench in {benchmark_for(s) for s in symbols} | {DEFAULT_BENCHMARK}:
        if bench not in symbols:
            symbols.append(bench)
    data, issues = md.load_universe(symbols)
    data = {s: md.drop_unfinished_bar(s, df) for s, df in data.items()}  # only finished daily candles
    today = max(df.index[-1] for df in data.values()).date()
    result = dip_scan(data, names, today)

    from . import earnings
    from .weekly_scan import scan

    rows = scan(data, names, today)
    watch = {c.symbol for c in result.candidates + list(result.near_misses)} | {r.symbol for r in rows if r.candidate}
    calendar_today = dt.date.today()
    reports = earnings.next_earnings(sorted(watch), calendar_today)
    warn = {s: w for s, d in reports.items() if (w := earnings.warning(d, calendar_today))}
    message = format_message(result, issues, today, warn)
    print(message)

    token, chat_id = get_telegram_credentials()
    if token and chat_id:
        send_telegram_message(token, chat_id, message)
    else:
        logger.warning("TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID nicht gesetzt, nur Konsolenausgabe")

    # the alert is out; journal and dashboard problems must not stop it
    try:
        logger.info("Journal: %d neue Zeile(n)", append_journal(result.candidates))
    except Exception:
        logger.exception("Journal konnte nicht geschrieben werden")
    try:
        from .dashboard_data import build_snapshot, write_snapshot

        write_snapshot(build_snapshot(data, rows, result, issues, today, reports=reports, warnings=warn))
        logger.info("Dashboard-Daten geschrieben")
    except Exception:
        logger.exception("Dashboard-Snapshot fehlgeschlagen")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.exit(run())
