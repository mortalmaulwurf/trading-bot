"""Builds the static dashboard (site/dashboard/) and sends zone alerts.

    python -m src.dashboard.build            # real data from Yahoo Finance, then alerts
    python -m src.dashboard.build --demo     # synthetic data, no network, no alerts
    python -m src.dashboard.build --no-alerts

Output: index.html, app.js, style.css and data.json. Serve the folder with any web server (see docs/nas-dashboard.md).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from ..config import REPO_ROOT
from . import market_data, sectors
from .alerts import run_alerts
from .demo_data import synthetic_daily
from .universe import Universe, load_universe
from .zones import ZoneParams, analyze

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
OUTPUT_DIR = REPO_ROOT / "site" / "dashboard"
CANDLES = {"1d": 130, "1w": 104}   # bars shown per chart
SCHEMA_VERSION = 1


def _round(x: Optional[float]) -> Optional[float]:
    return None if x is None or pd.isna(x) else round(float(x), 4)


def _clean(obj: object) -> object:
    """Recursively rounds floats and turns NaN into None so the JSON is valid."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if hasattr(obj, "item"):          # numpy scalar -> Python scalar
        obj = obj.item()
    if isinstance(obj, bool) or obj is None or isinstance(obj, (str, int)):
        return obj
    return _round(obj) if isinstance(obj, float) else obj


def _timeframe(df: pd.DataFrame, params: ZoneParams, window: int) -> Optional[dict]:
    res = analyze(df, params, window=window)
    if res is None:
        return None
    tail = df.iloc[-window:]
    res["candles"] = [
        [d.strftime("%Y-%m-%d"), r.Open, r.High, r.Low, r.Close, r.Volume] for d, r in zip(tail.index, tail.itertuples())
    ]
    return res


def build_dataset(
    universe: Universe,
    frames: dict[str, pd.DataFrame],
    errors: dict[str, str],
    stale: list[str],
    now: Optional[dt.datetime] = None,
    demo: bool = False,
) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    daily = {s: market_data.drop_unfinished_bar(f, now) for s, f in frames.items()}
    closes = {s: f["Close"] for s, f in daily.items()}
    etf_rows_cfg = [
        {"symbol": a.symbol, "name": a.name, "group": a.group} for a in universe.assets if a.kind == "etf"
    ]
    table = sectors.sector_table(closes, etf_rows_cfg, universe.benchmark)
    bench_close = closes.get(universe.benchmark)
    bench_perf = sectors.performance(bench_close, sectors.BARS_3M) if bench_close is not None else None

    assets = []
    for a in universe.assets:
        df = daily.get(a.symbol)
        if df is None or df.empty:
            continue
        tfs = {}
        for tf, frame in (("1d", df), ("1w", market_data.to_weekly(df, now))):
            built = _timeframe(frame, universe.zone, CANDLES[tf])
            if built:
                tfs[tf] = built
        if not tfs:
            errors.setdefault(a.symbol, "Zu wenig Kursdaten für die Zonen-Berechnung")
            continue
        assets.append({
            "symbol": a.symbol, "name": a.name, "kind": a.kind, "sector": a.sector,
            "perf_3m": sectors.performance(df["Close"], sectors.BARS_3M),
            "perf_1m": sectors.performance(df["Close"], sectors.BARS_1M),
            "last_date": df.index[-1].strftime("%Y-%m-%d"),
            "stale": a.symbol in stale,
            "tf": tfs,
        })
    cleaned = _clean({
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "demo": demo,
        "benchmark": universe.benchmark,
        "sectors": table,
        "rotation": sectors.rotation_summary(table, bench_perf),
        "assets": assets,
        "errors": errors,
    })
    assert isinstance(cleaned, dict)
    return cleaned


def write_site(dataset: dict, output_dir: Path = OUTPUT_DIR) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "app.js", "style.css"):
        shutil.copyfile(STATIC_DIR / name, output_dir / name)
    path = output_dir / "data.json"
    path.write_text(json.dumps(dataset, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path


def main(argv: Optional[list[str]] = None, download: Optional[Callable[[str, int], pd.DataFrame]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="synthetic data, no network, no alerts")
    parser.add_argument("--no-alerts", action="store_true")
    parser.add_argument("--notify-initial", action="store_true", help="also send alerts on the very first run")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--max-age-hours", type=float, default=6.0, help="cache lifetime of downloaded data")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    universe = load_universe()
    symbols = [a.symbol for a in universe.assets]
    if args.demo:
        frames = {s: synthetic_daily(s) for s in symbols}
        errors: dict[str, str] = {}
        stale: list[str] = []
    else:
        fetched = market_data.fetch_all(
            symbols, max_age_hours=args.max_age_hours, download=download or market_data.fetch_daily
        )
        frames, errors, stale = fetched.frames, fetched.errors, fetched.stale
    if not frames:
        logger.error("No market data at all - dashboard not updated")
        return 1

    dataset = build_dataset(universe, frames, dict(errors), stale, demo=args.demo)
    path = write_site(dataset, args.output)
    logger.info("Dashboard written: %s (%d assets, %d errors)", path, len(dataset["assets"]), len(dataset["errors"]))

    if not args.demo and not args.no_alerts:
        events = run_alerts(dataset["assets"], universe.alerts, notify_initial=args.notify_initial)
        logger.info("Alerts this run: %d", len(events))
    return 0


if __name__ == "__main__":
    sys.exit(main())
