"""Zone alerts: Telegram message when an asset newly enters a zone or a reversal is confirmed.

Only notifies (paper trading, no orders). State is kept in a JSON file so each transition is sent once.
The first run only records the current state, otherwise every asset already in a zone would fire at once.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from ..config import REPO_ROOT, get_telegram_credentials
from ..notifier import send_telegram_message
from .universe import AlertSettings

logger = logging.getLogger(__name__)

STATE_PATH = REPO_ROOT / "data" / "alert_state.json"
_MARKDOWN_UNSAFE = "_*`["


def _safe(text: str) -> str:
    return "".join(ch for ch in str(text) if ch not in _MARKDOWN_UNSAFE)


def _fmt(value: float) -> str:
    return f"{value:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def find_events(assets: list[dict], previous: dict[str, int], settings: AlertSettings) -> tuple[list[dict], dict[str, int]]:
    """Compares the current status of each asset/timeframe with the stored one.

    Fires when an asset goes from outside into the zone (1), or the reversal turns confirmed (3).
    Returns (events, new_state). `assets` is the structure from build.build_dataset.
    """
    events: list[dict] = []
    state: dict[str, int] = {}
    for asset in assets:
        for tf in settings.timeframes:
            res = asset.get("tf", {}).get(tf)
            if not res:
                continue
            key = f"{asset['symbol']}|{tf}"
            status = res["status"]
            state[key] = status
            before = previous.get(key, 0)
            kind = None
            if status == 3 and before != 3:
                kind = "confirmed"
            elif status == 1 and before == 0:
                kind = "in_zone"
                if settings.in_zone_requires_trend_ok and not res["trend_ok"]:
                    kind = None
            if kind is None:
                continue
            ratio = res.get("vol_ratio") or 0.0
            if ratio < settings.min_vol_ratio:
                continue
            events.append({"kind": kind, "symbol": asset["symbol"], "name": asset["name"], "tf": tf, "res": res})
    return events, state


def format_message(events: list[dict], site_url: str = "") -> str:
    lines = [f"📍 *Zonen-Alarm* – {len(events)} Meldung(en)"]
    for e in events:
        res, zone = e["res"], e["res"]["zone"]
        tf = "Tag" if e["tf"] == "1d" else "Woche"
        head = "✅ Umkehr bestätigt" if e["kind"] == "confirmed" else "Kurs in der Zone"
        vol = f"{res['vol_ratio']:.1f}x Ø-Volumen" if res.get("vol_ratio") else "Volumen unbekannt"
        lines.append(
            f"\n*{_safe(e['name'])}* ({_safe(e['symbol'])}, {tf}) – {head}\n"
            f"Kurs {_fmt(res['last_close'])} · Zone {_fmt(zone['bottom'])}–{_fmt(zone['top'])} · Ziel {_fmt(zone['target'])}\n"
            f"Volumen {vol} · Trend {'ok' if res['trend_ok'] else 'nicht ok'}"
        )
        plan = res.get("plan")
        if e["kind"] == "confirmed" and plan:
            lines.append(f"Stopp {_fmt(plan['stop'])} · CRV {plan['crv']:.1f} · Max-Einstieg {_fmt(plan['max_entry'])} · {plan['qty']} Stk")
    lines.append("\nNur Papier-Trade, keine Order.")
    if site_url:
        lines.append(f"🔗 {site_url}")
    return "\n".join(lines)


def run_alerts(
    assets: list[dict],
    settings: AlertSettings,
    state_path: Path = STATE_PATH,
    site_url: str = "",
    notify_initial: bool = False,
    send=send_telegram_message,
    credentials: Optional[tuple[Optional[str], Optional[str]]] = None,
) -> list[dict]:
    """Detects events, sends them (if credentials exist) and stores the new state. Returns the events."""
    first_run = not state_path.exists()
    previous: dict[str, int] = {}
    if not first_run:
        previous = {k: int(v) for k, v in json.loads(state_path.read_text(encoding="utf-8")).items()}
    events, state = find_events(assets, previous, settings)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    if first_run and not notify_initial:
        logger.info("First run: stored %d states, no alerts sent", len(state))
        state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")
        return []
    sent = True
    if events:
        token, chat_id = credentials or get_telegram_credentials()
        if token and chat_id:
            sent = send(token, chat_id, format_message(events, site_url))
        else:
            logger.warning("%d alerts found, TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID not set (nothing sent)", len(events))
            sent = False
    if sent:  # keep the old state on failure so the next run retries
        state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")
    return events
