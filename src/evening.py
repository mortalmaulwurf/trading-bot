"""Abendlauf (Mo–Fr nach US-Börsenschluss): F3-Signale, Dip-Liste zur Beobachtung, Journal, Dashboard.

Gestartet wie bisher mit `python -m src.dip_scan` (der Aufgabenplaner bleibt unverändert).
Reihenfolge: erst die Telegram-Nachricht, dann Journal und Dashboard-Daten, deren Fehler die
Nachricht nie verhindern dürfen.
"""
from __future__ import annotations

import datetime as dt
import logging

from . import dip_scan as dip
from . import earnings
from . import f3_scan
from . import market_data as md
from .config import get_telegram_credentials
from .notifier import send_telegram_message
from .weekly_scan import DEFAULT_BENCHMARK, benchmark_for, load_universe_config, scan

logger = logging.getLogger(__name__)


def f3_journal_rows(signals: list[f3_scan.F3Signal]) -> list[dip.DipCandidate]:
    """New F3 entries in the journal's columns (zone = breakout level, target = exit level)."""
    return [
        dip.DipCandidate(
            date=s.date, symbol=s.symbol, name=s.name, close=s.close, high20=s.breakout, dip_pct=0.0,
            zone="20T-Ausbruch", zone_price=s.breakout, zone_dist_pct=round((s.breakout / s.close - 1) * 100, 1),
            stop=s.stop, target_name="Ausstieg 20T-Tief", target=s.exit_level, crv=0.0,
        )
        for s in signals if s.status == "neu" and s.shares  # skipped signals (no whole share) are not journaled
    ]


def run() -> int:
    names = load_universe_config()
    symbols = list(names)
    for bench in {benchmark_for(s) for s in symbols} | {DEFAULT_BENCHMARK}:
        if bench not in symbols:
            symbols.append(bench)
    data, issues = md.load_universe(symbols)
    data = {s: md.drop_unfinished_bar(s, df) for s, df in data.items()}  # only finished daily candles
    today = max(df.index[-1] for df in data.values()).date()

    f3 = f3_scan.f3_scan(data, names)
    result = dip.dip_scan(data, names, today)
    rows = scan(data, names, today)

    watch = ({s.symbol for s in f3} | {c.symbol for c in result.candidates + list(result.near_misses)}
             | {r.symbol for r in rows if r.candidate})
    calendar_today = dt.date.today()
    reports = earnings.next_earnings(sorted(watch), calendar_today)
    warn = {s: w for s, d in reports.items() if (w := earnings.warning(d, calendar_today))}

    message = "\n".join(
        [f"*Abendlauf {today:%d.%m.%Y}*", ""]
        + f3_scan.format_section(f3, warn)
        + ["", dip.format_message(result, issues, today, warn, observation=True), "",
           "_Keine Anlageberatung. Im Chart prüfen, dann im Journal eintragen._"]
    )
    print(message)
    token, chat_id = get_telegram_credentials()
    if token and chat_id:
        send_telegram_message(token, chat_id, message)
    else:
        logger.warning("TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID nicht gesetzt, nur Konsolenausgabe")

    try:
        n_f3 = dip.append_journal(f3_journal_rows(f3), strategy="f3")
        n_dip = dip.append_journal(result.candidates, strategy="dip")
        logger.info("Journal: %d F3, %d Dip neu", n_f3, n_dip)
    except Exception:
        logger.exception("Journal konnte nicht geschrieben werden")
    try:
        from .dashboard_data import build_snapshot, write_snapshot

        write_snapshot(build_snapshot(data, rows, result, issues, today, reports=reports, warnings=warn, f3=f3))
        logger.info("Dashboard-Daten geschrieben")
    except Exception:
        logger.exception("Dashboard-Snapshot fehlgeschlagen")
    return 0
