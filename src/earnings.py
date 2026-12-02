"""Nächster Quartalszahlen-Termin je Symbol (Quelle yfinance), mit Tages-Cache.

Nur eine Warnung, kein Filter: Die Regeln der Dip-Liste bleiben unverändert.
Hintergrund: Am Zahlentag kann der Kurs über Nacht unter den Stop springen, das geplante
Risiko von 15 EUR gilt dann nicht mehr.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

logger = logging.getLogger(__name__)

CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "earnings.json"
WARN_DAYS = 14  # warn when the report is at most this many calendar days ahead


def _first_date(value: Any) -> Optional[dt.date]:
    """yfinance returns a date, a datetime, a Timestamp or a list of those, depending on version."""
    items = value if isinstance(value, (list, tuple)) else [value]
    dates = []
    for v in items:
        if isinstance(v, dt.datetime):
            dates.append(v.date())
        elif isinstance(v, dt.date):
            dates.append(v)
        elif hasattr(v, "date"):
            try:
                dates.append(v.date())
            except Exception:  # noqa: BLE001 - unknown type from the source
                pass
    return min(dates) if dates else None


def fetch_yahoo_earnings(symbol: str) -> Optional[dt.date]:
    import yfinance as yf

    cal = yf.Ticker(symbol).calendar
    if isinstance(cal, dict):
        return _first_date(cal.get("Earnings Date"))
    if cal is not None and hasattr(cal, "loc") and "Earnings Date" in getattr(cal, "index", []):
        return _first_date(list(cal.loc["Earnings Date"]))
    return None


def next_earnings(
    symbols: Iterable[str],
    today: dt.date,
    cache_path: Path = CACHE_PATH,
    fetch: Callable[[str], Optional[dt.date]] = fetch_yahoo_earnings,
) -> dict[str, Optional[dt.date]]:
    """Upcoming report date per symbol (None = unknown or none ahead). Looked up at most once a day."""
    cache: dict[str, dict[str, Optional[str]]] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cache = {}
    out: dict[str, Optional[dt.date]] = {}
    for sym in symbols:
        entry = cache.get(sym)
        if not entry or entry.get("checked") != today.isoformat():
            try:
                d = fetch(sym)
            except Exception as exc:  # noqa: BLE001 - a missing date must never stop the scan
                logger.info("%s: Zahlen-Termin nicht abrufbar (%s)", sym, exc)
                d = None
            entry = {"checked": today.isoformat(), "date": d.isoformat() if d else None}
            cache[sym] = entry
        d = dt.date.fromisoformat(entry["date"]) if entry.get("date") else None
        out[sym] = d if d and d >= today else None
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass
    return out


def warning(report: Optional[dt.date], today: dt.date) -> Optional[str]:
    """Short German warning if the report is close, else None."""
    if report is None:
        return None
    days = (report - today).days
    if days > WARN_DAYS:
        return None
    when = "heute" if days == 0 else "morgen" if days == 1 else f"in {days} Tagen"
    return f"Zahlen {when} ({report:%d.%m.})"
