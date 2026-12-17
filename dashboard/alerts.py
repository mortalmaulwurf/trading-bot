"""Lokale Historie und Telegram-Versand ohne URLs oder Antworten im Log."""

import http.client
import json
import os
import sqlite3

from . import digest, preferences


def enabled():
    return bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def send(text):
    connection = http.client.HTTPSConnection("api.telegram.org", timeout=10)
    try:
        body = json.dumps({"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text})
        connection.request(
            "POST",
            "/bot" + os.environ["TELEGRAM_BOT_TOKEN"] + "/sendMessage",
            body,
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        return response.status == 200 and json.load(response).get("ok") is True
    except (OSError, http.client.HTTPException, ValueError, KeyError, AttributeError):
        # Verbindungsfehler können den vollständigen Pfad mit Token enthalten.
        return False
    finally:
        connection.close()


def message(asset, event):
    reason = (
        "Zone erreicht"
        if event["kind"] == "zone"
        else f"Umkehr bestätigt ({event['pattern']})"
    )
    ratio = event["ratio"]
    comparison = (
        f"{ratio:.2f} × 20-Tage-Schnitt".replace(".", ",")
        if ratio is not None
        else "kein Vergleich"
    )
    volume = f"{event['volume']:,.0f}".replace(",", ".")
    price = f"{event['close']:.2f}".replace(".", ",")
    return (
        f"{asset['symbol']} · {asset['name']} · {reason}\n"
        f"{event['day']} · Schluss {price} {asset['currency']}\n"
        f"Volumen {volume} · {comparison}"
    )


def init_reviews(db):
    db.execute("""CREATE TABLE IF NOT EXISTS reviews(
            symbol TEXT, day TEXT, kind TEXT, state TEXT, PRIMARY KEY(symbol,day,kind))""")


def init(db: sqlite3.Connection):
    init_reviews(db)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS snapshots(symbol TEXT PRIMARY KEY, day TEXT, data TEXT);
        CREATE TABLE IF NOT EXISTS alerts(symbol TEXT, day TEXT, kind TEXT, text TEXT, status TEXT,
                                            PRIMARY KEY(symbol, day, kind));
    """)


def record(db, asset, data, events):
    symbol = asset["symbol"]
    last = db.execute("SELECT day FROM snapshots WHERE symbol=?", (symbol,)).fetchone()
    if last and data["day"] < last[0]:
        raise ValueError("Veraltete Daten")
    channels = preferences.read(db)
    with db:
        for event in events:
            # Beim Erststart nur die jüngste Kerze melden, ältere Signale als Historie zeigen.
            fresh = event["day"] > last[0] if last else event["day"] == data["day"]
            notify = enabled() and channels.get("telegram_" + event["kind"], True)
            status = ("pending" if notify else "local") if fresh else "history"
            inserted = db.execute(
                "INSERT OR IGNORE INTO alerts VALUES(?,?,?,?,?)",
                (symbol, event["day"], event["kind"], message(asset, event), status),
            )
            if inserted.rowcount and fresh:
                db.execute(
                    "INSERT OR IGNORE INTO reviews VALUES(?,?,?,'new')",
                    (symbol, event["day"], event["kind"]),
                )
        db.execute(
            "INSERT OR REPLACE INTO snapshots VALUES(?,?,?)",
            (symbol, data["day"], json.dumps(data, allow_nan=False)),
        )


def deliver(db, symbols):
    if not enabled():
        return
    settings = preferences.read(db)
    selected = []
    with db:
        for record in db.execute(
            "SELECT rowid, symbol, kind, text FROM alerts WHERE status='pending' ORDER BY day DESC"
        ).fetchall():
            item = digest.Signal(*record)
            if digest.allowed(item, symbols, settings, "telegram"):
                selected.append(item)
            else:
                db.execute(
                    "UPDATE alerts SET status='local' WHERE rowid=?", (item.rowid,)
                )
    if not selected:
        return
    text = (
        selected[0].text
        if len(selected) == 1
        else f"Marktradar · {len(selected)} Signale\n" + digest.summary(selected, 30)
    )
    if send(text):
        with db:
            db.executemany(
                "UPDATE alerts SET status='sent' WHERE rowid=?",
                [(s.rowid,) for s in selected],
            )


def history(db, symbols):
    init_reviews(db)
    results = db.execute(
        """SELECT a.symbol, a.day, a.kind, a.text, a.status, r.state
           FROM alerts a LEFT JOIN reviews r USING(symbol,day,kind)
           ORDER BY a.day DESC, a.rowid DESC"""
    )
    events = []
    for s, day, k, text, status, state in results:
        if s not in symbols or (
            len(events) >= 100 and state not in ("watch", "archive")
        ):
            continue
        if not state:
            state = (
                "new"
                if status != "history" and (not events or day == events[0]["day"])
                else "history"
            )
        events.append(
            {
                "symbol": s,
                "day": day,
                "kind": k,
                "text": text,
                "status": status,
                "state": state,
            }
        )
    return events
