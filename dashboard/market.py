"""US-Handelstage und Kurse über das Marktdatenmodul des Bots."""

from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from src.data_fetcher import fetch_daily

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo("America/New_York")


def watchlists():
    config = yaml.safe_load(
        (ROOT / "config/dashboard.yaml").read_text(encoding="utf-8")
    )
    assets = {}
    for group in ("Sector ETFs", "Sector Universe"):
        for symbol, name, sector in config[group]:
            asset = assets.setdefault(
                symbol,
                {
                    "symbol": symbol,
                    "name": name,
                    "sector": sector,
                    "currency": "USD",
                    "groups": [],
                },
            )
            asset["groups"].append(group)
    return assets


def completed(frame, now):
    # US-Aktien und ETFs, 15 Minuten Puffer zum regulären Börsenschluss.
    local = now.astimezone(NY)
    dates = frame.index.date
    return frame[
        (dates < local.date())
        | ((dates == local.date()) & (local.time() >= time(16, 15)))
    ]


def fx_rates(now):
    try:
        fx = fetch_daily("EURUSD=X", 30)["Close"]
        return {
            day.date().isoformat(): 1 / float(value)
            for day, value in fx.items()
            if value > 0 and day.date() <= now.date()
        }
    except Exception:  # noqa: BLE001 - Fremdanbieter, bei Ausfall keine Stückzahl
        return {}
