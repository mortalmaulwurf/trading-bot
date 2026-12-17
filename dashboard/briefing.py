"""Optionale Morgen- und Sektorberichte nach dem stündlichen Scan."""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

from . import alerts
from .rotation import current, rotations, weekly_report


def stage(a):
    return (
        3
        if a.get("confirmed")
        else 2
        if a.get("pattern")
        else int(bool(a.get("inside")))
    )


def report(assets, today):
    recent = [a for a in assets if current(a, today)]
    spy = next((a for a in recent if a.get("benchmark")), None)
    light = "Offen"
    if spy and spy.get("sma") and len(spy.get("bars", [])) >= 51:
        light = (
            "Rot"
            if spy["price"] <= spy["sma"]
            else ("Grün" if spy["bars"][-1][4] > spy["bars"][-51][4] else "Gelb")
        )
    stocks = [
        a
        for a in recent
        if "Sector Universe" in a["groups"]
        and a.get("zone")
        and a["zone"]["bottom"] <= a["price"] < a["zone"]["poc"]
        and a.get("distance") is not None
        and (stage(a) or a["distance"] <= 3)
    ]
    stocks.sort(
        key=lambda a: (
            -stage(a),
            not a.get("trend"),
            abs(a["distance"]),
            -(a.get("ratio") or 0),
            a["symbol"],
        )
    )
    # Erst die bisherige Auswahl festlegen, dann innerhalb gleicher Signal- und Trendstufen sortieren.
    sectors = rotations(assets, today)
    picks = sorted(
        stocks[:5],
        key=lambda a: (
            -stage(a),
            not a.get("trend"),
            -sectors.get(a.get("etf"), {}).get("bonus", 0),
        ),
    )
    lines = [
        f"Morgenbericht · {today:%d.%m.%Y}",
        f"Marktampel SPY · {light}",
        f"{len(recent)}/{len(assets)} Werte aktuell",
        "Top 5 zur Beobachtung",
    ]
    labels = ["Nahe Zone", "Zone berührt", "Umkehrkerze", "Bestätigt"]
    for a in picks:
        volume = f"{a['ratio']:.1f}× Ø" if a.get("ratio") is not None else "–"
        lines.append(
            f"{a['symbol']} · {labels[stage(a)]} · Abstand {a['distance']:+.2f} % · Volumen {volume}"
        )
    if not stocks:
        lines.append("Keine passenden Aktien.")
    return "\n".join(lines)


def deliver(db, assets, quotes, now=None):
    if not alerts.enabled():
        return
    local = (now or datetime.now(ZoneInfo("Europe/Berlin"))).astimezone(
        ZoneInfo("Europe/Berlin")
    )
    weekly = (
        local.weekday() == 6
        and 17 <= local.hour < 21
        and os.getenv("WEEKLY_ROTATION") == "1"
    )
    morning = (
        local.weekday() < 5
        and 7 <= local.hour < 10
        and os.getenv("MORNING_REPORT") == "1"
    )
    if not (weekly or morning):
        return
    today = local.date()
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS briefings(day TEXT PRIMARY KEY)")
        if db.execute(
            "SELECT 1 FROM briefings WHERE day=?", (today.isoformat(),)
        ).fetchone():
            return
        rows = [{**asset, **quotes.get(s, {})} for s, asset in assets.items()]
        text = weekly_report(rows, today) if weekly else report(rows, today)
        if text and alerts.send(text):
            db.execute("INSERT INTO briefings VALUES (?)", (today.isoformat(),))
