"""NAS-wide notification settings. Credentials stay in the environment."""

import json
import os

SIGNALS = ("telegram_zone", "telegram_confirmed", "push_zone", "push_confirmed")


def read(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS notifications(name TEXT PRIMARY KEY, active INTEGER NOT NULL)"
    )
    defaults = dict.fromkeys(SIGNALS, True)
    defaults.update(
        push_etf=False,
        telegram_etf=False,
        morning=os.getenv("MORNING_REPORT") == "1",
        weekly=os.getenv("WEEKLY_ROTATION") == "1",
    )
    defaults.update(
        (key, bool(value))
        for key, value in db.execute("SELECT name, active FROM notifications")
    )
    return defaults


def initialize(db):
    """Prefer previously registered devices once, preserving later user choices."""
    read(db)
    db.execute(
        "CREATE TABLE IF NOT EXISTS favorites(symbol TEXT PRIMARY KEY, active INTEGER NOT NULL)"
    )
    # Previous versions stored a snapshot only for opted-in push devices.
    with db:
        for endpoint, raw in db.execute("SELECT endpoint, symbols FROM push_priority"):
            symbols = json.loads(raw)
            if symbols:
                db.executemany(
                    "INSERT OR IGNORE INTO favorites VALUES (?,1)",
                    [(s,) for s in symbols],
                )
                db.execute(
                    "INSERT OR IGNORE INTO push_favorites VALUES (?)", (endpoint,)
                )
        db.execute("DELETE FROM push_priority")
    mobile = db.execute("SELECT 1 FROM push_subscriptions LIMIT 1").fetchone()
    with db:
        for key in SIGNALS:
            db.execute(
                "INSERT OR IGNORE INTO notifications VALUES (?,?)",
                (key, not mobile or key.startswith("push_")),
            )


def save(db, name, active):
    with db:
        db.execute("INSERT OR REPLACE INTO notifications VALUES (?,?)", (name, active))
        if not active and name.startswith("telegram_"):
            db.execute(
                "UPDATE alerts SET status='local' WHERE kind=? AND status='pending'",
                (name.removeprefix("telegram_"),),
            )


def favorites(db):
    return [
        row[0]
        for row in db.execute(
            "SELECT symbol FROM favorites WHERE active=1 ORDER BY symbol"
        )
    ]


def update_favorites(db, symbols, action):
    # Keep explicit removals so a later device import cannot resurrect them.
    sql = "INSERT OR IGNORE" if action == "migrate" else "INSERT OR REPLACE"
    with db:
        db.executemany(
            sql + " INTO favorites(symbol, active) VALUES (?, ?)",
            [(symbol, action != "remove") for symbol in symbols],
        )
        return favorites(db)
