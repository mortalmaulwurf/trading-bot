"""One summary per scan and channel, with confirmations first."""

import re
from typing import NamedTuple


class Signal(NamedTuple):
    rowid: int
    symbol: str
    kind: str
    text: str


def allowed(signal, symbols, settings, channel):
    if signal.symbol not in symbols:
        return False
    asset = symbols[signal.symbol] if isinstance(symbols, dict) else {}
    fund = asset.get("benchmark") or "Sector ETFs" in asset.get("groups", [])
    return settings[channel + "_" + signal.kind] and (
        not fund or settings[channel + "_etf"]
    )


def summary(signals, limit=4):
    lines = []
    for kind, label in (("confirmed", "Bestätigt"), ("zone", "Zone")):
        items = [item.symbol for item in signals if item.kind == kind]
        if items:
            names = ", ".join(items[:limit])
            more = len(items) - limit
            lines.append(
                f"{label} ({len(items)}) · {names}" + (f" +{more}" if more > 0 else "")
            )
    ratios = [
        float(match[1].replace(",", "."))
        for item in signals
        if (match := re.search(r"(\d+,\d+) × 20-Tage-Schnitt", item.text))
    ]
    lines.append(
        f"Volumen über Ø (20 Tage) · {sum(v > 1 for v in ratios)}/{len(ratios)}"
        if ratios
        else "Volumenvergleich fehlt"
    )
    return "\n".join(lines)
