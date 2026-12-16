"""Sector performance and rotation for the heatmap.

Everything is based on ETF prices. That shows where buyers were active, not real fund flows
(those need ETF creation/redemption data, which Yahoo does not provide).
"""
from __future__ import annotations

from typing import Optional

import pandas as pd

BARS_1M = 21
BARS_3M = 63


def performance(close: pd.Series, bars: int) -> Optional[float]:
    """Percent change over the last `bars` trading days, None if there is not enough history."""
    if len(close) <= bars or close.iloc[-1 - bars] <= 0:
        return None
    return float((close.iloc[-1] / close.iloc[-1 - bars] - 1) * 100)


def _diff(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else a - b


def sector_table(closes: dict[str, pd.Series], etfs: list[dict], benchmark: str) -> list[dict]:
    """One row per sector ETF: performance 1M/3M, relative to the benchmark, and rotation.

    rotation = relative 1M performance minus one third of the relative 3M performance, minus the mean of
    all sectors, so the values add up to zero. Positive: the sector gained more in the last month than
    its 3-month pace compared to the other sectors (money is arriving). Negative: it lost momentum.
    """
    bench = closes.get(benchmark)
    b1 = performance(bench, BARS_1M) if bench is not None else None
    b3 = performance(bench, BARS_3M) if bench is not None else None
    rows = []
    for etf in etfs:
        close = closes.get(etf["symbol"])
        if close is None or close.empty:
            continue
        p1, p3 = performance(close, BARS_1M), performance(close, BARS_3M)
        rel1, rel3 = _diff(p1, b1), _diff(p3, b3)
        rotation = None if rel1 is None or rel3 is None else rel1 - rel3 / 3
        rows.append({
            "symbol": etf["symbol"], "name": etf["name"], "group": etf.get("group"),
            "perf_1m": p1, "perf_3m": p3, "rel_1m": rel1, "rel_3m": rel3, "rotation": rotation,
        })
    known = [r["rotation"] for r in rows if r["rotation"] is not None]
    if known:
        mean = sum(known) / len(known)
        for r in rows:
            if r["rotation"] is not None:
                r["rotation"] -= mean
    return rows


def rotation_summary(rows: list[dict], benchmark_perf_3m: Optional[float], top: int = 3) -> dict:
    """Beginner view: which sectors run, which lag, where momentum moves from and to, risk mood."""
    ranked = [r for r in rows if r["perf_3m"] is not None]
    ranked.sort(key=lambda r: r["perf_3m"], reverse=True)
    movers = sorted([r for r in rows if r["rotation"] is not None], key=lambda r: r["rotation"])
    sources = [r for r in movers if r["rotation"] < 0][:top]
    targets = [r for r in reversed(movers) if r["rotation"] > 0][:top]
    arrows = [{"from": s["symbol"], "to": t["symbol"]} for s, t in zip(sources, targets)]

    def mean(group: str) -> Optional[float]:
        vals = [r["perf_3m"] for r in rows if r["group"] == group and r["perf_3m"] is not None]
        return sum(vals) / len(vals) if vals else None

    off, dfn = mean("offensiv"), mean("defensiv")
    mood = None
    if off is not None and dfn is not None:
        spread = off - dfn
        mood = {"spread": spread, "label": "Risiko-an" if spread > 2 else "Risiko-aus" if spread < -2 else "Neutral"}
    return {
        "leaders": [r["symbol"] for r in ranked[:top]],
        "laggards": [r["symbol"] for r in ranked[-top:][::-1]],
        "arrows": arrows,
        "mood": mood,
        "benchmark_perf_3m": benchmark_perf_3m,
    }
