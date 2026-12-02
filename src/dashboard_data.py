"""Snapshot für das Web-Dashboard: alles, was die Seite anzeigt, in einer JSON-Datei.

Wird nach jedem Dip-Lauf geschrieben (data/dashboard.json). Die Web-App liest nur diese
Datei und das Journal, sie holt selbst keine Kurse.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from . import dip_scan as dip
from . import market_data as md
from .volume_profile import compute_volume_profile
from .weekly_scan import ScanRow, completed_weekly
from .zones import compute_zones

SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "dashboard.json"
CHART_BARS = 250          # about one year of daily bars
SPARK_WEEKS = 26
PROFILE_BINS = 30
ACCOUNT_EUR = 1500.0
RISK_PER_TRADE_EUR = 15.0
MAX_POSITIONS = 3
LOSS_LIMIT_EUR = 150.0


def currency_for(symbol: str) -> str:
    return "EUR" if symbol.endswith(".DE") else "USD"


def position_size(close: float, stop: float, risk: float = RISK_PER_TRADE_EUR) -> tuple[int, float]:
    """Whole shares for the given risk (in the quote currency, no FX conversion) and the real risk."""
    per_share = close - stop
    if per_share <= 0:
        return 0, 0.0
    shares = int(math.floor(risk / per_share))
    return shares, round(shares * per_share, 2)


def _bars(daily: pd.DataFrame) -> list[dict[str, Any]]:
    tail = daily.iloc[-CHART_BARS:]
    return [
        {"d": f"{i:%Y-%m-%d}", "o": round(float(r.Open), 4), "h": round(float(r.High), 4),
         "l": round(float(r.Low), 4), "c": round(float(r.Close), 4), "v": float(r.Volume)}
        for i, r in tail.iterrows()
    ]


def _profile(daily: pd.DataFrame) -> list[dict[str, float]]:
    year = daily[daily.index.year == daily.index[-1].year]
    if len(year) < 20:
        return []
    p = compute_volume_profile(year, bins=PROFILE_BINS)
    edges = p.price_bin_edges
    return [{"lo": round(float(edges[i]), 4), "hi": round(float(edges[i + 1]), 4), "v": float(v)}
            for i, v in enumerate(p.volume_by_bin)]


def _sma30w(daily: pd.DataFrame) -> list[dict[str, Any]]:
    close = daily["Close"].resample("W-FRI").last().dropna()
    sma = close.rolling(30).mean().dropna()
    start = daily.index[-CHART_BARS:][0]
    return [{"d": f"{i:%Y-%m-%d}", "v": round(float(v), 4)} for i, v in sma.items() if i >= start]


def _chart(daily: pd.DataFrame) -> dict[str, Any]:
    zones = compute_zones(daily)
    return {"levels": [{"name": l.name, "price": l.price} for l in zones.levels],
            "bars": _bars(daily), "profile": _profile(daily), "sma30w": _sma30w(daily)}


def _candidate(c: dip.DipCandidate, daily: pd.DataFrame, status: str) -> dict[str, Any]:
    shares, real_risk = position_size(c.close, c.stop)
    zones = compute_zones(daily)
    return {
        **asdict(c), "status": status, "currency": currency_for(c.symbol),
        "shares": shares, "real_risk": real_risk,
        "levels": [{"name": l.name, "price": l.price} for l in zones.levels],
        "bars": _bars(daily), "profile": _profile(daily), "sma30w": _sma30w(daily),
    }


def _weekly(row: ScanRow, daily: pd.DataFrame, today: dt.date) -> dict[str, Any]:
    """Weekly-scan row plus chart data, so every trend stock can be opened on the page."""
    w = completed_weekly(daily, today)["Close"].iloc[-SPARK_WEEKS:]
    close = float(daily["Close"].iloc[-1])
    high20 = float(daily["High"].iloc[-dip.HIGH_LOOKBACK:].max())
    zones = compute_zones(daily)
    return {
        **asdict(row), "spark": [round(float(x), 4) for x in w],
        "last": round(close, 4), "currency": currency_for(row.symbol),
        "dip_pct": round((1 - close / high20) * 100, 1),
        "levels": [{"name": l.name, "price": l.price} for l in zones.levels],
        "bars": _bars(daily), "profile": _profile(daily), "sma30w": _sma30w(daily),
    }


def build_snapshot(
    data: dict[str, pd.DataFrame],
    rows: list[ScanRow],
    result: dip.DipResult,
    issues: list[md.DataIssue],
    today: dt.date,
    now: Optional[dt.datetime] = None,
    reports: Optional[dict[str, Optional[dt.date]]] = None,
    warnings: Optional[dict[str, str]] = None,
    f3: Optional[list] = None,
) -> dict[str, Any]:
    reports, warnings = reports or {}, warnings or {}

    def earn(sym: str) -> dict[str, Optional[str]]:
        d = reports.get(sym)
        return {"earnings": d.isoformat() if d else None, "earnings_warning": warnings.get(sym)}

    def cut(sym: str) -> pd.DataFrame:
        return data[sym][data[sym].index <= pd.Timestamp(today)]

    return {
        "generated_at": (now or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="minutes"),
        "date": f"{today:%Y-%m-%d}",
        "funnel": result.funnel,
        "f3": [{**asdict(x), **_chart(cut(x.symbol)), **earn(x.symbol)} for x in (f3 or [])],
        "candidates": [{**_candidate(c, cut(c.symbol), "kandidat"), **earn(c.symbol)} for c in result.candidates],
        "near_misses": [{**_candidate(c, cut(c.symbol), "knapp"), **earn(c.symbol)} for c in result.near_misses],
        "weekly": [{**_weekly(r, cut(r.symbol), today), **earn(r.symbol)} for r in rows if r.candidate],
        "issues": [f"{i.symbol}: {i.message}" for i in issues],
        "rules": {
            "dip_min_pct": dip.DIP_MIN_PCT, "zone_tol_pct": dip.ZONE_TOL_PCT, "min_crv": dip.MIN_CRV,
            "target_min_atr": dip.TARGET_MIN_ATR, "account_eur": ACCOUNT_EUR,
            "risk_per_trade_eur": RISK_PER_TRADE_EUR, "max_positions": MAX_POSITIONS,
            "loss_limit_eur": LOSS_LIMIT_EUR,
        },
    }


def write_snapshot(snapshot: dict[str, Any], path: Path = SNAPSHOT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
