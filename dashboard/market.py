"""US- und Xetra-Handelstage und Kurse über das Marktdatenmodul des Bots."""

from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from src.data_fetcher import fetch_daily

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = {
    "USD": (ZoneInfo("America/New_York"), time(16, 15)),
    "EUR": (ZoneInfo("Europe/Berlin"), time(17, 45)),
}


def watchlists():
    config = yaml.safe_load(
        (ROOT / "config/dashboard.yaml").read_text(encoding="utf-8")
    )
    assets = {}
    styles = {}
    for style, tickers in config["Sektorgruppen"].items():
        for ticker in tickers:
            if ticker in styles:
                raise ValueError(f"{ticker} ist mehreren Sektorgruppen zugeordnet")
            styles[ticker] = style
    sectors = dict(config["Sector ETFs"])
    if styles.keys() != sectors.keys():
        raise ValueError(
            "Sektorgruppen und ETF-Liste müssen dieselben Symbole enthalten"
        )

    def add(symbol, name, etf=None, group=None):
        if symbol in assets:
            raise ValueError(f"Doppeltes Symbol in dashboard.yaml: {symbol}")
        assets[symbol] = {
            "symbol": symbol,
            "name": name,
            "sector": sectors[etf] if etf else None,
            "etf": etf,
            "style": styles.get(etf),
            "currency": "EUR" if symbol.endswith(".DE") else "USD",
            "groups": [group] if group else [],
            "benchmark": group is None,
        }

    add(*config["Benchmark"])
    for symbol, name in config["Sector ETFs"]:
        add(symbol, name, symbol, "Sector ETFs")
    for symbol, name, etf in config["Sector Universe"]:
        add(symbol, name, etf, "Sector Universe")
    return assets


def completed(frame, now, currency="USD"):
    # Beide Handelsplätze mit 15 Minuten Puffer zum regulären Schluss.
    zone, cutoff = SESSIONS[currency]
    local = now.astimezone(zone)
    dates = frame.index.date
    return frame[
        (dates < local.date()) | ((dates == local.date()) & (local.time() >= cutoff))
    ]


def fx_rates(now):
    try:
        fx = fetch_daily("EURUSD=X", 550)["Close"]
        return {
            day.date().isoformat(): 1 / float(value)
            for day, value in fx.items()
            if value > 0 and day.date() <= now.date()
        }
    except Exception:  # noqa: BLE001 - Fremdanbieter, bei Ausfall keine Stückzahl
        return {}
