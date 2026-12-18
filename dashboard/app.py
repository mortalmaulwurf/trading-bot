"""Ein Hintergrundscan pro NAS, beliebig viele lesende Browser."""

import asyncio
import hashlib
import json
import os
import re
import sqlite3
from contextlib import asynccontextmanager, closing
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.data_fetcher import fetch_daily

from . import (
    alerts,
    briefing,
    fundamentals,
    intraday,
    journal,
    preferences,
    push,
    quotes,
    rotation,
)
from .market import ROOT, completed, fx_rates, watchlists
from .sizing import Sizing, trade
from .strategy import analyze

DATA = Path(os.getenv("DASHBOARD_DIR", ROOT / ".dashboard"))


def reprice_cached(quote, sizing, currency):
    """Alte Aktienpläne beim Neustart nicht als Zertifikate ausgeben."""

    def reprice(plan):
        rate = 1.0 if currency == "EUR" else plan.get("eur_per_unit")
        return trade(plan["entry"], plan["stop"], plan["target"], sizing, rate)

    if quote.get("plan"):
        quote["plan"] = reprice(quote["plan"])
    quote["boxes"] = [
        {"day": box["day"], **updated}
        for box in quote.get("boxes", [])
        if (updated := reprice(box))
    ]


class Scanner:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        self.path = DATA / "dashboard.sqlite3"
        self.assets = watchlists()
        self.sizing = Sizing.load()
        self.quotes = {}
        self.events = []
        self.updated = None
        self.busy = False
        self.failed = False
        with closing(sqlite3.connect(self.path)) as db:
            alerts.init(db)
            push.init(db)
            preferences.initialize(db)
            journal.initialize(db)
            self.events = alerts.history(db, self.assets)
            for symbol, data in db.execute("SELECT symbol, data FROM snapshots"):
                if symbol not in self.assets:
                    continue
                quote = json.loads(data)

                reprice_cached(quote, self.sizing, self.assets[symbol]["currency"])
                self.quotes[symbol] = {**quote, "cached": True}

    def scan(self):
        now = datetime.now(UTC)
        rates = fx_rates(now)
        with closing(sqlite3.connect(self.path)) as db:
            for symbol, asset in self.assets.items():
                try:
                    frame = completed(fetch_daily(symbol, 550), now, asset["currency"])
                    data, events = analyze(
                        frame,
                        self.sizing,
                        rates if asset["currency"] == "USD" else None,
                    )
                    alerts.record(db, asset, data, events)
                    self.quotes[symbol] = data
                except sqlite3.Error:
                    raise
                except Exception:  # noqa: BLE001 - ein defektes Symbol darf den Scan nicht abbrechen
                    self.quotes[symbol] = {**self.quotes.get(symbol, {}), "error": True}
            # Die verlinkten Signale müssen schon beim Eintreffen der ersten Nachricht sichtbar sein.
            self.events = alerts.history(db, self.assets)
            # Telegram setzt pending auf sent. Web-Push muss die neuen Signale vorher sehen.
            push.deliver(db, DATA, self.assets)
            alerts.deliver(db, self.assets)
            briefing.deliver(db, self.assets, self.quotes)
            self.events = alerts.history(db, self.assets)
            self.updated = datetime.now(UTC).isoformat()

    async def run(self):
        while True:
            self.busy = True
            try:
                await asyncio.to_thread(self.scan)
                self.failed = False
            except Exception:  # noqa: BLE001 - Scan später wiederholen, keine fremden Fehlermeldungen ausgeben
                self.failed = True
            finally:
                self.busy = False
            await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app):
    app.state.scanner = Scanner()
    app.state.feed = quotes.QuoteFeed()
    task = asyncio.create_task(app.state.scanner.run())
    try:
        yield
    finally:
        tasks = [task]
        if app.state.feed.task:
            tasks.append(app.state.feed.task)
        for job in tasks:
            job.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


app.add_middleware(GZipMiddleware, minimum_size=4096, compresslevel=3)


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/api/dashboard")
async def dashboard():
    scanner = app.state.scanner
    with closing(sqlite3.connect(scanner.path)) as db:
        channels = preferences.read(db)
        favorites = preferences.favorites(db)
        devices = db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0]
    now = datetime.now(UTC)
    feed = app.state.feed
    feed.request(scanner.assets, now)
    assets = []
    for symbol, asset in scanner.assets.items():
        daily = scanner.quotes.get(symbol, {})
        quote = quotes.display(daily, feed.ticks.get(symbol), now, asset["currency"])
        assets.append({**asset, **daily, "quote": quote})
    return {
        "assets": assets,
        "quoting": bool(feed.task and not feed.task.done()),
        "rotation": rotation.rotations(assets, datetime.now(UTC).date()),
        "sizing": asdict(scanner.sizing),
        "events": scanner.events,
        "telegram": alerts.enabled(),
        "channels": channels,
        "favorites": favorites,
        "devices": devices,
        "updated": scanner.updated,
        "ui_version": UI_VERSION,
        "version": os.getenv("MARKTRADAR_VERSION", ""),
        "busy": scanner.busy,
        "failed": scanner.failed,
    }


class ChannelSetting(BaseModel):
    name: Literal[
        "telegram_zone",
        "telegram_confirmed",
        "push_zone",
        "push_confirmed",
        "push_etf",
        "telegram_etf",
        "morning",
        "weekly",
    ]
    active: bool = Field(strict=True)


@app.put("/api/notifications")
def change_channel(setting: ChannelSetting):
    with closing(sqlite3.connect(app.state.scanner.path)) as db:
        preferences.save(db, setting.name, setting.active)
        return preferences.read(db)


class Review(BaseModel):
    symbol: str = Field(max_length=32)
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    kind: Literal["zone", "confirmed"]
    state: Literal["new", "watch", "done", "archive"]


@app.put("/api/review")
def review_signal(item: Review):
    scanner = app.state.scanner
    with closing(sqlite3.connect(scanner.path)) as db:
        key = (item.symbol, item.day, item.kind)
        if not db.execute(
            "SELECT 1 FROM alerts WHERE symbol=? AND day=? AND kind=?", key
        ).fetchone():
            raise HTTPException(404, "Signal fehlt.")
        with db:
            db.execute(
                "INSERT OR REPLACE INTO reviews VALUES(?,?,?,?)", (*key, item.state)
            )
        scanner.events = alerts.history(db, scanner.assets)
    return {"ok": True}


class Certificate(BaseModel):
    symbol: str = Field(max_length=32)
    ratio: float = Field(ge=0.000001, le=1000)
    barrier: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    ask_eur: float | None = Field(default=None, ge=0.000001, le=1e7)
    financing_eur: float | None = Field(default=None, ge=0, le=1e5)
    spread_pct: float = Field(ge=0, le=100)
    fees_eur: float | None = Field(default=None, ge=0, le=1e5)


@app.post("/api/certificate")
async def estimate(product: Certificate):
    """Unverbindliche Rechnung für den angezeigten Schlusskurs, ohne Speicherung."""
    scanner = app.state.scanner
    plan = scanner.quotes.get(product.symbol, {}).get("plan")
    if not plan:
        raise HTTPException(404, "Kein gültiger Plan für diesen Basiswert.")
    if product.barrier is not None and product.barrier >= plan["stop"]:
        return {key: plan[key] for key in ("entry", "stop", "target")} | {
            "reason": "barrier"
        }
    try:
        sizing = replace(
            scanner.sizing,
            certificate_ratio=product.ratio,
            financing_eur=product.financing_eur,
            spread_pct=product.spread_pct,
            fees_eur=product.fees_eur
            if product.fees_eur is not None
            else scanner.sizing.fees_eur,
            free_from_units=scanner.sizing.free_from_units
            if product.fees_eur is None
            else None,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return trade(
        plan["entry"],
        plan["stop"],
        plan["target"],
        sizing,
        plan["eur_per_unit"],
        product.ask_eur,
    )


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushSubscription(BaseModel):
    endpoint: str = Field(max_length=2048, pattern=r"^https://")
    keys: PushKeys


class PushEndpoint(BaseModel):
    endpoint: str = Field(max_length=2048, pattern=r"^https://")


@app.get("/api/journal")
def read_journal(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with closing(sqlite3.connect(app.state.scanner.path)) as db:
        return journal.read(db)


@app.put("/api/journal")
def save_journal(change: journal.Change):
    with closing(sqlite3.connect(app.state.scanner.path)) as db:
        try:
            result = journal.write(db, change)
        except ValueError:
            raise HTTPException(422, "Journal voll.") from None
    if result is None:
        raise HTTPException(409, "Journal wurde auf einem anderen Gerät geändert.")
    return result


class FavoriteChange(BaseModel):
    action: Literal["add", "remove", "migrate"]
    symbols: list[str] = Field(max_length=200)


@app.put("/api/favorites")
def change_favorites(change: FavoriteChange):
    scanner = app.state.scanner
    if not set(change.symbols).issubset(scanner.assets):
        raise HTTPException(422, "Unbekanntes Symbol.")
    with closing(sqlite3.connect(scanner.path)) as db:
        return preferences.update_favorites(db, set(change.symbols), change.action)


class PushPriority(PushEndpoint):
    active: bool


@app.post("/api/push/priority")
def push_priority(priority: PushPriority):
    with closing(sqlite3.connect(app.state.scanner.path)) as db, db:
        if not db.execute(
            "SELECT 1 FROM push_subscriptions WHERE endpoint=?", (priority.endpoint,)
        ).fetchone():
            raise HTTPException(404, "Gerät fehlt.")
        if priority.active:
            db.execute("INSERT OR IGNORE INTO push_favorites VALUES(?)", (priority.endpoint,))
        else:
            db.execute("DELETE FROM push_favorites WHERE endpoint=?", (priority.endpoint,))
    return {"ok": True}


@app.get("/api/push/key")
async def push_key():
    return {"publicKey": await asyncio.to_thread(push.public_key, DATA)}


@app.post("/api/push/subscribe")
async def push_subscribe(sub: PushSubscription):
    with closing(sqlite3.connect(app.state.scanner.path)) as db:
        if not push.subscribe(db, sub.endpoint, sub.keys.p256dh, sub.keys.auth):
            raise HTTPException(409, "Zu viele Geräte angemeldet.")
    return {"ok": True}


@app.post("/api/push/unsubscribe")
async def push_unsubscribe(sub: PushEndpoint):
    with closing(sqlite3.connect(app.state.scanner.path)) as db:
        push.unsubscribe(db, sub.endpoint)
    return {"ok": True}


@app.get("/api/company/{symbol}")
def company_data(symbol: str):
    asset = app.state.scanner.assets.get(symbol)
    if not asset or "Sector Universe" not in asset["groups"]:
        raise HTTPException(404, "Nur für Aktien verfügbar.")
    try:
        result = fundamentals.company(symbol, asset["etf"])
    except Exception:  # noqa: BLE001 - upstream errors can contain private details
        result = None
    if not result:
        raise HTTPException(503, "Kein Jahresabschluss verfügbar.")
    return result


@app.get("/api/intraday/{symbol}")
async def intraday_candles(symbol: str, tf: Literal["1h", "4h"] = "1h"):
    """Stunden- oder 4-Stunden-Kerzen eines Watchlist-Symbols, nur abgeschlossene Kerzen."""
    if symbol not in app.state.scanner.assets:
        raise HTTPException(404, "Unbekanntes Symbol.")
    try:
        bars = await asyncio.to_thread(intraday.bars, symbol, tf)
    except Exception:  # noqa: BLE001 - Fremdanbieter, Details nicht an den Browser geben
        raise HTTPException(503, "Intraday-Kurse sind gerade nicht verfügbar.") from None
    return {"symbol": symbol, "tf": tf, "bars": bars}


STATIC = ROOT / "dashboard/static"


def ui_version(directory: Path) -> str:
    digest = hashlib.sha256(os.getenv("MARKTRADAR_VERSION", "").encode())
    for path in sorted(directory.iterdir()):
        if path.suffix in {".js", ".css", ".html"}:
            digest.update(path.name.encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()[:16]


UI_VERSION = ui_version(STATIC)


@app.get("/")
@app.get("/index.html")
async def index():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = html.replace("<head>", f'<head><meta name="ui-version" content="{UI_VERSION}">')
    html = re.sub(r'(src|href)="(/[^"]+\.(?:js|css))"', rf'\1="\2?v={UI_VERSION}"', html)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


app.mount("/", StaticFiles(directory=STATIC, html=True))
