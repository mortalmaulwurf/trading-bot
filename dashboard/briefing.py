"""Optionaler Morgenbericht nach dem stündlichen Scan."""

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

from . import alerts


def current(asset, today):
    return (
        asset.get("day")
        and not asset.get("error")
        and not asset.get("cached")
        and 0 <= (today - date.fromisoformat(asset["day"])).days <= 4
        and (asset.get("price") or 0) > 0
    )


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
    lines = [
        f"Morgenbericht · {today:%d.%m.%Y}",
        f"Marktampel SPY · {light}",
        f"{len(recent)}/{len(assets)} Werte aktuell",
        "Top 5 zur Beobachtung",
    ]
    labels = ["Nahe Zone", "Zone berührt", "Umkehrkerze", "Bestätigt"]
    for a in stocks[:5]:
        volume = f"{a['ratio']:.1f}× Ø" if a.get("ratio") is not None else "–"
        lines.append(
            f"{a['symbol']} · {labels[stage(a)]} · Abstand {a['distance']:+.2f} % · Volumen {volume}"
        )
    if not stocks:
        lines.append("Keine passenden Aktien.")
    return "\n".join(lines)


def deliver(db, assets, quotes, now=None):
    if os.getenv("MORNING_REPORT") != "1" or not alerts.enabled():
        return
    local = (now or datetime.now(ZoneInfo("Europe/Berlin"))).astimezone(
        ZoneInfo("Europe/Berlin")
    )
    if local.weekday() >= 5 or not 7 <= local.hour < 10:
        return
    today = local.date()
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS briefings(day TEXT PRIMARY KEY)")
        if db.execute(
            "SELECT 1 FROM briefings WHERE day=?", (today.isoformat(),)
        ).fetchone():
            return
        rows = [{**asset, **quotes.get(s, {})} for s, asset in assets.items()]
        if alerts.send(report(rows, today)):
            db.execute("INSERT INTO briefings VALUES (?)", (today.isoformat(),))
