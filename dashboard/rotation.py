"""Sektorvergleich auf gemeinsamen Handelstagen, unabhängig von den Signalregeln."""

from datetime import date
from math import isfinite


def current(asset, today):
    return (
        asset.get("day")
        and not asset.get("error")
        and not asset.get("cached")
        and 0 <= (today - date.fromisoformat(asset["day"])).days <= 4
        and (asset.get("price") or 0) > 0
    )


def phase(lead, change):
    if not lead or not change:
        return "Neutral"
    if change > 0:
        return "Führend" if lead > 0 else "Aufholend"
    return "Nachlassend" if lead > 0 else "Schwach"


def _closes(asset):
    return {
        b[0]: b[4]
        for b in asset.get("bars", [])
        if isinstance(b[4], (int, float)) and isfinite(b[4]) and b[4] > 0
    }


def rotations(assets, today):
    """X = Vorsprung vor SPY, Y = Veränderung des Vorsprungs, jeweils in Prozentpunkten."""
    spy = next((a for a in assets if a.get("benchmark")), None)
    if not spy or not current(spy, today):
        return {}
    prices = _closes(spy)
    result = {}
    for etf in assets:
        if "Sector ETFs" not in etf["groups"] or not current(etf, today):
            continue
        tape = _closes(etf)
        days = sorted(prices.keys() & tape.keys())
        if len(days) < 43 or days[-1] != spy["day"] or days[-1] != etf["day"]:
            continue
        path = _history(prices, tape, days)
        x, y = path[-1]
        result[etf["symbol"]] = {
            "lead": x,
            "change": y,
            "phase": phase(x, y),
            "path": path,
            "bonus": int(y > 0),
        }
    return result


def _history(prices, tape, days):
    def lead(offset):
        start, end = days[-22 - offset], days[-1 - offset]
        return round(100 * (tape[end] / tape[start] - prices[end] / prices[start]), 2)

    points = []
    for offset in (15, 10, 5, 0):
        if len(days) >= 43 + offset:
            x = lead(offset)
            points.append((x, round(x - lead(offset + 21), 2)))
    return points


def weekly_report(assets, today):
    values = rotations(assets, today)
    if not values:
        return None
    lines = [
        f"Sektorrotation · {today:%d.%m.%Y}",
        "Vorsprung vor SPY über 21 Handelstage in Prozentpunkten",
    ]
    for symbol in sorted(values, key=lambda s: -values[s]["lead"]):
        item = values[symbol]
        lead = f"{item['lead']:+.2f}".replace(".", ",")
        lines.append(f"{symbol} · {lead} · {item['phase']}")
    missing = [
        a["symbol"]
        for a in assets
        if "Sector ETFs" in a["groups"] and a["symbol"] not in values
    ]
    if missing:
        lines.append("Ohne Vergleich · " + ", ".join(missing))
    lines.append("Alle Signale bleiben unabhängig vom Sektor aktiv.")
    return "\n".join(lines)
