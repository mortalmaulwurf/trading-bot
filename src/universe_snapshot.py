"""Weekly snapshot of the index membership (S&P 500 + Nasdaq 100) with GICS sectors.

Why: the scan universe (data/universe_big.json) is cached and never refreshes by itself, and a Wikipedia list is a
volunteer-maintained source. This module (1) stores the current members with their sector, (2) logs every change to
data/universe_changes.csv, which builds a point-in-time membership history from now on, (3) rejects an implausible
list (wrong count, unusually many changes) and keeps the last good one, and (4) shows where the scan universe differs.

It never changes the scan universe itself; that stays a decision of the user.
Sectors are today's GICS classification (older signals get the current sector).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Sequence

from . import big_universe as bu

logger = logging.getLogger(__name__)

LIVE_PATH = bu.DATA_DIR / "universe_live.json"
CHANGES_PATH = bu.DATA_DIR / "universe_changes.csv"
COUNT_RANGES = {"sp500": (480, 510), "ndx100": (90, 110)}   # listed symbols per index (S&P 500 has ~503 tickers)
MAX_CHANGES_PER_WEEK = 12      # more additions + removals than this in one week points to a broken source
DELIMITER = ";"
CHANGE_COLUMNS = ["date", "symbol", "change", "sector"]

Lists = dict[str, dict[str, Optional[str]]]    # index key -> {symbol: sector}


@dataclass(frozen=True)
class SnapshotResult:
    members: dict[str, str]                 # symbol -> sector ("" if unknown); last good state if this run failed
    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    baseline: bool = False                  # first snapshot: nothing to compare with
    fresh: bool = False                     # members come from this run's fetch


def fetch_members() -> Lists:
    """Current members per index from Wikipedia. Raises if any list cannot be loaded."""
    return {key: dict(bu.parse_members(bu.fetch(title))) for key, (title, _minimum) in bu.PAGES.items()}


def check_counts(lists: Lists) -> list[str]:
    problems = []
    for key, (low, high) in COUNT_RANGES.items():
        n = len(lists.get(key, {}))
        if not low <= n <= high:
            problems.append(f"{key}: {n} Symbole (erwartet {low} bis {high})")
    return problems


def merge(lists: Lists) -> dict[str, str]:
    """One symbol -> sector map; the S&P 500 sector wins if a symbol is in both lists."""
    merged: dict[str, str] = {}
    for key in sorted(lists, key=lambda k: k != "sp500"):
        for symbol, sector in lists[key].items():
            if not merged.get(symbol):
                merged[symbol] = sector or ""
    return merged


def read_live(path: Path = LIVE_PATH) -> Optional[dict[str, Any]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data.get("members"), dict) and data.get("date") else None
    except (OSError, ValueError):
        logger.warning("%s unlesbar, wird neu aufgebaut", path)
        return None


def sector_map(path: Path = LIVE_PATH) -> dict[str, str]:
    live = read_live(path)
    return dict(live["members"]) if live else {}


def _write_live(path: Path, today: dt.date, members: Mapping[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"date": f"{today:%Y-%m-%d}", "members": dict(sorted(members.items()))},
                              ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _append_changes(path: Path, today: dt.date, rows: Sequence[tuple[str, str, str]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8-sig" if write_header else "utf-8") as f:
        w = csv.writer(f, delimiter=DELIMITER)
        if write_header:
            w.writerow(CHANGE_COLUMNS)
        for symbol, change, sector in rows:
            w.writerow([f"{today:%Y-%m-%d}", symbol, change, sector])


def _clean(text: object) -> str:
    return " ".join(str(text).replace("_", " ").replace("*", " ").split())[:100]   # safe for Telegram Markdown


def snapshot(today: dt.date, fetcher: Optional[Callable[[], Lists]] = None, live_path: Path = LIVE_PATH,
             changes_path: Path = CHANGES_PATH) -> SnapshotResult:
    """Fetch the lists, validate, store and log changes. On any problem the last good state is returned."""
    old = read_live(live_path)
    old_members: dict[str, str] = dict(old["members"]) if old else {}
    since = f" (letzter guter Stand: {old['date']})" if old else " (noch kein Stand gespeichert)"
    try:
        lists = (fetcher or fetch_members)()
    except Exception as exc:
        logger.warning("Indexliste nicht ladbar: %s", exc)
        return SnapshotResult(old_members, warnings=(f"Indexliste nicht ladbar: {_clean(exc)}{since}",))
    problems = check_counts(lists)
    if problems:
        return SnapshotResult(old_members, warnings=(f"Indexliste unplausibel, nicht übernommen: {_clean('; '.join(problems))}{since}",))
    members = merge(lists)
    added = sorted(set(members) - set(old_members)) if old else []
    removed = sorted(set(old_members) - set(members)) if old else []
    if len(added) + len(removed) > MAX_CHANGES_PER_WEEK:
        return SnapshotResult(old_members, warnings=(
            f"{len(added) + len(removed)} Änderungen an der Indexliste auf einmal, unüblich, nicht übernommen. "
            f"Quelle prüfen; zum Neustart data/universe_live.json löschen{since}",))
    _write_live(live_path, today, members)
    _append_changes(changes_path, today, [(s, "neu", members[s]) for s in added] + [(s, "raus", old_members[s]) for s in removed])
    return SnapshotResult(members, tuple(added), tuple(removed), baseline=old is None, fresh=True)


def scan_gap(members: Mapping[str, str], scan_symbols: Sequence[str]) -> tuple[list[str], list[str]]:
    """(in the index but not in the scan universe, in the scan universe but no longer in the index)."""
    scan = set(scan_symbols)
    return sorted(set(members) - scan), sorted(scan - set(members))


def _short(names: Sequence[str], limit: int = 8) -> str:
    if not names:
        return "–"
    return ", ".join(names[:limit]) + (f" … (+{len(names) - limit})" if len(names) > limit else "")


def message_lines(result: SnapshotResult, scan_symbols: Sequence[str]) -> list[str]:
    lines = [f"⚠ {w}" for w in result.warnings]
    if result.baseline:
        lines.append(f"Indexliste erstmals gespeichert ({len(result.members)} Werte), ab jetzt werden Änderungen gemeldet.")
    if result.added or result.removed:
        lines.append(f"Index-Änderungen: neu {_short(result.added)} · raus {_short(result.removed)}")
    if result.members:
        missing, stale = scan_gap(result.members, scan_symbols)
        if missing or stale:
            lines.append(f"Scan-Universum weicht ab: im Index, nicht im Scan: {_short(missing)} · "
                         f"im Scan, nicht mehr im Index: {_short(stale)}")
    return lines
