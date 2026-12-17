"""Web-Push für neue Alarme auf dem Handy. Der VAPID-Schlüssel entsteht lokal und bleibt im Datenverzeichnis."""

import base64
import json
import logging
import os
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from . import preferences

logger = logging.getLogger(__name__)
MAX_SUBSCRIPTIONS = 10
SITE_URL = os.getenv("SITE_URL", "https://knacs-marktradar.synology.me")


def init(db: sqlite3.Connection):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS push_subscriptions(
            endpoint TEXT PRIMARY KEY, p256dh TEXT NOT NULL, auth TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS push_sent(alert_rowid INTEGER PRIMARY KEY);
    """)


def _key_path(data_dir: Path) -> Path:
    return data_dir / "vapid_private.pem"


def _vapid(data_dir: Path) -> Vapid:
    path = _key_path(data_dir)
    if not path.exists():
        key = Vapid()
        key.generate_keys()
        # Rechte vor dem Schreiben setzen, damit der Schlüssel nie für andere lesbar ist.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.close(fd)
        key.save_key(path)
    return Vapid.from_file(str(path))


def public_key(data_dir: Path) -> str:
    raw = _vapid(data_dir).public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def subscribe(db: sqlite3.Connection, endpoint: str, p256dh: str, auth: str) -> bool:
    count = db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0]
    exists = db.execute(
        "SELECT 1 FROM push_subscriptions WHERE endpoint=?", (endpoint,)
    ).fetchone()
    if not exists and count >= MAX_SUBSCRIPTIONS:
        return False
    with db:
        db.execute(
            "INSERT OR REPLACE INTO push_subscriptions VALUES(?,?,?)", (endpoint, p256dh, auth)
        )
    return True


def unsubscribe(db: sqlite3.Connection, endpoint: str):
    with db:
        db.execute("DELETE FROM push_subscriptions WHERE endpoint=?", (endpoint,))


def _payload(asset_symbol: str, kind: str, text: str) -> str:
    """Kurze Sperrbildschirmfassung des gespeicherten Alarms, auch für alte Einträge."""
    heading, _, body = text.partition("\n")
    signal = "Umkehr bestätigt" if kind == "confirmed" else "Zone erreicht"
    price_line, _, volume_line = body.partition("\n")
    price = price_line.partition(" · Schluss ")[2]
    relative = volume_line.partition(" · ")[2]
    if price and relative:
        pattern = heading.partition("Umkehr bestätigt (")[2].removesuffix(")")
        volume = relative.replace(" × 20-Tage-Schnitt", "× Ø (20 Tage)")
        body = " · ".join(filter(None, [pattern, f"Schluss {price}"])) + f"\nVolumen {volume}"
    return json.dumps(
        {
            "title": f"{asset_symbol} · {signal}",
            "body": body,
            "url": "/?" + urlencode({"symbol": asset_symbol}),
            "tag": f"{asset_symbol}-{kind}",
        },
        ensure_ascii=False,
    )


def deliver(db: sqlite3.Connection, data_dir: Path, symbols) -> int:
    """Sendet jeden neuen Alarm einmal an alle Geräte. Ohne Geräte gilt der Alarm trotzdem als erledigt."""
    rows = db.execute(
        """SELECT rowid, symbol, kind, text FROM alerts
           WHERE status IN ('pending','local')
           AND rowid NOT IN (SELECT alert_rowid FROM push_sent)
           ORDER BY day, rowid"""
    ).fetchall()
    subscriptions = db.execute("SELECT endpoint, p256dh, auth FROM push_subscriptions").fetchall()
    sent = 0
    for rowid, symbol, kind, text in rows:
        if symbol not in symbols:
            continue
        active = preferences.read(db).get("push_" + kind, True)
        for endpoint, p256dh, auth in (subscriptions if active else []):
            try:
                webpush(
                    subscription_info={
                        "endpoint": endpoint,
                        "keys": {"p256dh": p256dh, "auth": auth},
                    },
                    data=_payload(symbol, kind, text),
                    vapid_private_key=str(_key_path(data_dir)),
                    vapid_claims={"sub": SITE_URL},
                    ttl=3600,
                    timeout=10,
                )
                sent += 1
            except WebPushException as exc:
                # 404/410: Gerät hat das Abo entfernt, dann nicht weiter senden.
                if exc.response is not None and exc.response.status_code in (404, 410):
                    unsubscribe(db, endpoint)
                else:
                    logger.warning("Web-Push fehlgeschlagen (Status %s)", getattr(exc.response, "status_code", "–"))
            except Exception:  # noqa: BLE001 - Netzfehler dürfen den Scan nicht abbrechen
                logger.warning("Web-Push nicht zustellbar")
        with db:
            db.execute("INSERT OR IGNORE INTO push_sent VALUES(?)", (rowid,))
    return sent
