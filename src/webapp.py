"""Web-Dashboard für das Heimnetz: Dip-Liste, Charts, Wochen-Scan und Journal.

Start: uvicorn src.webapp:app --host 0.0.0.0 --port 8000
Die App liest data/dashboard.json (schreibt der Dip-Lauf) und das Journal. Sie holt keine
Kurse und platziert keine Orders. Kein Login: nur im Heimnetz betreiben, nicht ins Internet freigeben.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from . import dip_scan as dip
from . import signal_features as sf
from .check import SYMBOL_RE, CheckError, check_symbol
from .dashboard_data import SNAPSHOT_PATH

STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Trading-Bot Dashboard", docs_url=None, redoc_url=None, openapi_url=None)
app.state.snapshot_path = SNAPSHOT_PATH
app.state.journal_path = dip.JOURNAL_PATH
app.state.features_path = sf.FEATURE_PATH
app.state.market_path = sf.MARKET_PATH


@app.middleware("http")
async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
    response: Response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


class Decision(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    symbol: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9.\-^]+$")
    decision: str
    reason: str = Field(default="", max_length=dip.MAX_REASON_LEN)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/app.js")
def script() -> FileResponse:
    return FileResponse(STATIC / "app.js", media_type="text/javascript")


@app.get("/weinstein")
def weinstein_page() -> FileResponse:
    return FileResponse(STATIC / "weinstein.html")


@app.get("/weinstein.js")
def weinstein_script() -> FileResponse:
    return FileResponse(STATIC / "weinstein.js", media_type="text/javascript")


def _read_market(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    import csv

    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=sf.DELIMITER))


@app.get("/api/weinstein")
def weinstein() -> dict[str, Any]:
    """Market breadth history, the funnel of the latest week and that week's signals (ledger features)."""
    market = _read_market(app.state.market_path)
    features = sf.read_features(app.state.features_path)
    latest = market[-1] if market else None
    signals = [r for r in features if latest and r["date"] == latest["date"]]
    tradable = sum(1 for r in signals if r.get("shares", "") not in ("", "0"))
    return {"market": market, "latest": latest, "signals": signals, "tradable": tradable}


@app.get("/api/snapshot")
def snapshot() -> Any:
    path: Path = app.state.snapshot_path
    if not path.exists():
        raise HTTPException(404, "Noch kein Lauf: erst die Dip-Liste starten (./update.sh).")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/check")
def check(symbol: str = "") -> Any:
    """Einzelabfrage für eine beliebige Aktie: holt live Kurse (Yahoo) und wendet F3 und Dip an."""
    if not SYMBOL_RE.match(symbol.strip()):
        raise HTTPException(422, "Ungültiges Kürzel. Erlaubt: Buchstaben, Zahlen, Punkt, Bindestrich, z. B. SAP.DE oder TSLA.")
    try:
        return check_symbol(symbol, with_chart=True)
    except CheckError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/journal")
def journal() -> list[dict[str, str]]:
    rows = dip.read_journal(app.state.journal_path)
    return sorted(rows, key=lambda r: (r["date"], r["symbol"]), reverse=True)


@app.post("/api/journal")
def decide(body: Decision) -> dict[str, bool]:
    if body.decision not in dip.DECISIONS:
        raise HTTPException(422, "Entscheidung muss genommen, verworfen, regelfehler oder leer sein.")
    if not dip.set_decision(body.date, body.symbol, body.decision, body.reason, app.state.journal_path):
        raise HTTPException(404, "Eintrag nicht im Journal.")
    return {"ok": True}
