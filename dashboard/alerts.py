"""Lokale Historie und Telegram-Versand ohne URLs oder Antworten im Log."""

import http.client
import json
import os
import sqlite3

from . import preferences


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


def init(db: sqlite3.Connection):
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
            db.execute(
                "INSERT OR IGNORE INTO alerts VALUES(?,?,?,?,?)",
                (symbol, event["day"], event["kind"], message(asset, event), status),
            )
        db.execute(
            "INSERT OR REPLACE INTO snapshots VALUES(?,?,?)",
            (symbol, data["day"], json.dumps(data, allow_nan=False)),
        )


def deliver(db, symbols):
    if not enabled():
        return
    for rowid, symbol, kind, text in db.execute(
        "SELECT rowid, symbol, kind, text FROM alerts WHERE status='pending' ORDER BY day"
    ).fetchall():
        if symbol not in symbols:
            continue
        if not preferences.read(db).get("telegram_" + kind, True):
            with db:
                db.execute("UPDATE alerts SET status='local' WHERE rowid=?", (rowid,))
            continue
        if not send(text):
            break  # Beim nächsten Durchlauf erneut versuchen.
        with db:
            db.execute("UPDATE alerts SET status='sent' WHERE rowid=?", (rowid,))


def history(db, symbols):
    results = db.execute(
        "SELECT symbol, day, kind, text, status FROM alerts ORDER BY day DESC, rowid DESC"
    )
    return [
        {"symbol": s, "day": day, "kind": k, "text": t, "status": status}
        for s, day, k, t, status in results
        if s in symbols
    ][:100]
