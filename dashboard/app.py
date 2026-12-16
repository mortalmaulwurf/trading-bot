"""Ein Hintergrundscan pro NAS, beliebig viele lesende Browser."""

import asyncio
import json
import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from src.data_fetcher import fetch_daily

from . import alerts
from .market import ROOT, completed, fx_rates, watchlists
from .strategy import analyze

DATA = Path(os.getenv("DASHBOARD_DIR", ROOT / ".dashboard"))


class Scanner:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        self.path = DATA / "dashboard.sqlite3"
        self.assets = watchlists()
        self.quotes = {}
        self.events = []
        self.updated = None
        self.busy = False
        self.failed = False
        with closing(sqlite3.connect(self.path)) as db:
            alerts.init(db)
            self.events = alerts.history(db, self.assets)
            for symbol, data in db.execute("SELECT symbol, data FROM snapshots"):
                self.quotes[symbol] = {**json.loads(data), "cached": True}

    def scan(self):
        now = datetime.now(UTC)
        rates = fx_rates(now)
        with closing(sqlite3.connect(self.path)) as db:
            for symbol, asset in self.assets.items():
                try:
                    frame = completed(fetch_daily(symbol, 550), now, asset["currency"])
                    data, events = analyze(frame, rates, asset["currency"])
                    alerts.record(db, asset, data, events)
                    self.quotes[symbol] = data
                except sqlite3.Error:
                    raise
                except Exception:  # noqa: BLE001 - ein defektes Symbol darf den Scan nicht abbrechen
                    self.quotes[symbol] = {**self.quotes.get(symbol, {}), "error": True}
            alerts.deliver(db, self.assets)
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
    task = asyncio.create_task(app.state.scanner.run())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


app.add_middleware(GZipMiddleware, minimum_size=4096, compresslevel=3)


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/api/dashboard")
async def dashboard():
    scanner = app.state.scanner
    return {
        "assets": [
            {**asset, **scanner.quotes.get(s, {})}
            for s, asset in scanner.assets.items()
        ],
        "events": scanner.events,
        "telegram": alerts.enabled(),
        "updated": scanner.updated,
        "busy": scanner.busy,
        "failed": scanner.failed,
    }


app.mount("/", StaticFiles(directory=ROOT / "dashboard/static", html=True))
