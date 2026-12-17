"""NAS-wide notification settings. Credentials stay in the environment."""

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
