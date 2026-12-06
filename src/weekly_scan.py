"""Wöchentlicher Scanner (Bauplan Baustein 1): Weinstein-Phasen und relative Stärke.

Ausführung: python -m src.weekly_scan  (Samstag bis Montag vor Börsenstart)

Die Schwellen unten sind vor jedem Test festgelegt und werden nicht nachjustiert.
Der Scanner platziert keine Orders und liefert nur eine Kandidatenliste.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import pandas as pd
import yaml

from . import market_data as md
from .config import CONFIG_DIR, get_telegram_credentials
from .notifier import send_telegram_message

logger = logging.getLogger(__name__)

SMA_WEEKS = 30
SLOPE_WEEKS = 4        # slope of the 30-week average over the last 4 weeks
FLAT_BAND = 0.01       # |slope| below 1 % counts as flat
RS_SMA_WEEKS = 52      # Mansfield: ratio to own 52-week average
MIN_WEEKS = SMA_WEEKS + 26
DEFAULT_BENCHMARK = "SPY"
BENCHMARKS = {".DE": "EXS1.DE"}  # suffix -> benchmark


@dataclass(frozen=True)
class ScanRow:
    symbol: str
    name: str
    stage: int
    close: float
    sma30: float
    slope_pct: float
    rs: Optional[float]
    benchmark: str
    candidate: bool


def classify_stage(weekly: pd.DataFrame) -> tuple[int, float, float, float]:
    """Return (stage 1-4, close, sma30, slope in %). Needs at least MIN_WEEKS weekly bars."""
    close = weekly["Close"]
    sma = close.rolling(SMA_WEEKS).mean()
    last_close, last_sma = float(close.iloc[-1]), float(sma.iloc[-1])
    slope = last_sma / float(sma.iloc[-1 - SLOPE_WEEKS]) - 1
    above = last_close > last_sma
    if slope > FLAT_BAND:
        stage = 2 if above else 3
    elif slope < -FLAT_BAND:
        stage = 4 if not above else 1
    else:  # flat average: base after a decline (1) or top after an advance (3)
        after_decline = last_sma < float(sma.iloc[-1 - 26])
        stage = 1 if after_decline else 3
    return stage, last_close, last_sma, slope * 100


def mansfield_rs(weekly: pd.DataFrame, bench_weekly: pd.DataFrame) -> Optional[float]:
    ratio = (weekly["Close"] / bench_weekly["Close"]).dropna()
    if len(ratio) < RS_SMA_WEEKS:
        return None
    return float(ratio.iloc[-1] / ratio.rolling(RS_SMA_WEEKS).mean().iloc[-1] - 1)


def benchmark_for(symbol: str) -> str:
    for suffix, bench in BENCHMARKS.items():
        if symbol.endswith(suffix):
            return bench
    return DEFAULT_BENCHMARK


def completed_weekly(daily: pd.DataFrame, today: dt.date) -> pd.DataFrame:
    """Weekly bars without the running week (label is the Friday of that week)."""
    weekly = md.to_weekly(daily)
    return weekly[weekly.index <= pd.Timestamp(today)]


def scan(
    data: dict[str, pd.DataFrame], names: dict[str, str], today: Optional[dt.date] = None
) -> list[ScanRow]:
    today = today or dt.date.today()
    weekly = {s: completed_weekly(df, today) for s, df in data.items()}
    rows: list[ScanRow] = []
    for symbol, w in weekly.items():
        if len(w) < MIN_WEEKS:
            logger.warning("%s: zu wenig Wochenkerzen (%d)", symbol, len(w))
            continue
        stage, close, sma, slope = classify_stage(w)
        bench = benchmark_for(symbol)
        rs = mansfield_rs(w, weekly[bench]) if bench in weekly and bench != symbol else None
        rows.append(
            ScanRow(symbol, names.get(symbol, symbol), stage, round(close, 2), round(sma, 2),
                    round(slope, 2), None if rs is None else round(rs, 4), bench,
                    candidate=stage == 2 and rs is not None and rs > 0)
        )
    rows.sort(key=lambda r: (not r.candidate, -(r.rs if r.rs is not None else -9)))
    return rows


def format_message(rows: list[ScanRow], issues: list[md.DataIssue], today: dt.date) -> str:
    cands = [r for r in rows if r.candidate]
    lines = [f"📊 *Wochen-Scan* {today:%d.%m.%Y} – {len(cands)} Kandidat(en) von {len(rows)}"]
    for r in cands:
        lines.append(f"• *{r.name}* `{r.symbol}` Phase 2 · RS {r.rs:+.1%} vs `{r.benchmark}` · "
                     f"{(r.close / r.sma30 - 1):+.1%} über 30-W-Linie")
    if not cands:
        lines.append("Keine Phase-2-Werte mit positiver relativer Stärke.")
    counts = {s: sum(1 for r in rows if r.stage == s) for s in (1, 2, 3, 4)}
    lines.append("Phasen: " + " · ".join(f"{s}: {n}" for s, n in counts.items()))
    problems = md.format_issues(issues).replace("_", " ")
    if problems:
        lines.append("\n" + problems)
    lines.append("\nKeine Anlageberatung. Nächster Schritt: Preiszonen je Kandidat prüfen.")
    return "\n".join(lines)


def load_universe_config(path: Optional[Path] = None) -> dict[str, str]:
    with open(path or CONFIG_DIR / "universe.yaml", "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return {e["symbol"]: e["name"] for key in ("etfs", "stocks") for e in (raw.get(key) or [])}


def run() -> int:
    today = dt.date.today()
    names = load_universe_config()
    symbols = list(names)
    for bench in {benchmark_for(s) for s in symbols} | {DEFAULT_BENCHMARK}:
        if bench not in symbols:
            symbols.append(bench)
    data, issues = md.load_universe(symbols)
    rows = scan(data, names, today)
    message = format_message(rows, issues, today)
    print(message)

    token, chat_id = get_telegram_credentials()
    if token and chat_id:
        send_telegram_message(token, chat_id, message)
    else:
        logger.warning("TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID nicht gesetzt, nur Konsolenausgabe")
    out = Path(__file__).resolve().parent.parent / "data" / "weekly_scan.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps([asdict(r) for r in rows], ensure_ascii=False, indent=1))
    try:  # paper tracking of the Weinstein breakout on the large universe; must never break the weekly scan
        from .weinstein_paper import run_paper

        run_paper(today)
    except Exception:
        logger.exception("Weinstein-Paper-Tracking fehlgeschlagen")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.exit(run())
