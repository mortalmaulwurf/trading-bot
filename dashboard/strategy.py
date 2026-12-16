"""Zone Reversal + CRV, Pine v6: Automatik um VAL, abgeschlossene Tageskerzen."""

from dataclasses import dataclass
from math import floor, isfinite

import numpy as np
import pandas as pd

LENGTH, ROWS = 120, 40
RISK, FEES, MIN_CRV = 15.0, 2.0, 2.0


@dataclass(frozen=True)
class Candle:
    day: str
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class Profile:
    val: float
    poc: float
    vah: float


def profile(low, high, typical, volume, rows=ROWS) -> Profile | None:
    """Pine legt das volle Volumen beim typischen Preis (H+L+C)/3 ab."""
    base = float(min(low))
    step = (float(max(high)) - base) / rows
    if step <= 0:
        return None
    indices = np.floor((typical - base) / step).astype(int).clip(0, rows - 1)
    weights = np.bincount(indices, weights=volume, minlength=rows)
    total = weights.sum()
    if total <= 0:
        return None
    left = right = peak = int(weights.argmax())
    area = weights[peak]
    while area < total * 0.70 and (left or right < rows - 1):
        below = weights[left - 1] if left else -1
        above = weights[right + 1] if right < rows - 1 else -1
        if above >= below:
            right += 1
            area += above
        else:
            left -= 1
            area += below
    return Profile(
        base + left * step, base + (peak + 0.5) * step, base + (right + 1) * step
    )


def atr14(candles):
    """Wilder-RMA mit dem arithmetischen Mittel der ersten 14 True Ranges."""
    previous = candles[0].close
    total = 0.0
    for i, c in enumerate(candles):
        tr = max(c.high - c.low, abs(c.high - previous), abs(c.low - previous))
        previous = c.close
        if i < 14:
            total += tr
            value = total / 14
        else:
            value = (13 * value + tr) / 14
        yield value if i >= 13 else None


def pattern(c: Candle, prev: Candle):
    body = abs(c.close - c.open)
    span = c.high - c.low
    wick = min(c.open, c.close) - c.low
    if c.low < prev.low and c.close > prev.high:
        return "Key Reversal"
    if (
        c.close > c.open
        and prev.close < prev.open
        and c.close >= prev.open
        and c.open <= prev.close
    ):
        return "Bullisches Engulfing"
    if (
        span > 0
        and wick >= 2 * max(body, span * 0.05)
        and c.close >= c.low + span * 2 / 3
    ):
        return "Hammer"
    return None


@dataclass(frozen=True)
class Signal:
    candle: Candle
    atr: float
    name: str


def evaluate(c, prev, levels, atr, pending):
    """Eine neue Umkehr hat wie in Pine Vorrang. Frist genau eine Folgekerze."""
    inside = bool(
        levels and c.low <= levels.val + 0.5 * atr and c.close >= levels.val - 0.5 * atr
    )
    name = pattern(c, prev) if inside else None
    if name:
        return inside, Signal(c, atr, name), None
    confirmed = pending if pending and c.close > pending.candle.high else None
    return inside, None, confirmed


def trade(entry, stop, target, eur_per_unit):
    """Preise in Kurswährung, Risikobudget inkl. Kosten in EUR."""
    if not 0 < stop < entry < target:
        return None
    risk = entry - stop
    factor = (MIN_CRV * RISK + FEES) / (RISK - FEES)
    qty = net = None
    if eur_per_unit and isfinite(eur_per_unit) and eur_per_unit > 0:
        qty = floor((RISK - FEES) / (risk * eur_per_unit))
        if qty:
            net = (qty * (target - entry) * eur_per_unit - FEES) / (
                qty * risk * eur_per_unit + FEES
            )
    maximum = (target + factor * stop) / (1 + factor)
    return {
        "entry": entry,
        "stop": stop,
        "target": target,
        "maximum": maximum,
        "crv": (target - entry) / risk,
        "qty": qty,
        "net": net,
        "ok": bool(qty and entry <= maximum),
    }


def analyze(frame: pd.DataFrame, rates: dict[str, float], currency="USD"):
    candles = [
        Candle(t.date().isoformat(), *map(float, row))
        for t, *row in frame[["Open", "High", "Low", "Close", "Volume"]].itertuples(
            name=None
        )
    ]
    if not candles or any(
        c.close <= 0
        or not all(map(isfinite, (c.open, c.high, c.low, c.close, c.volume)))
        for c in candles
    ):
        raise ValueError("Keine gültigen Tageskerzen")
    low, high, close, volume = (
        frame[["Low", "High", "Close", "Volume"]].to_numpy(dtype=float).T
    )
    typical = (low + high + close) / 3
    profiles = [None] * len(candles)
    pending = None
    inside = False
    events, bars, boxes = [], [], []
    for i, (c, atr) in enumerate(zip(candles, atr14(candles))):
        if i >= LENGTH:
            window = slice(i - LENGTH + 1, i + 1)
            profiles[i] = profile(
                low[window], high[window], typical[window], volume[window]
            )
        levels = profiles[i]
        was_inside = inside
        inside, pending, confirmed = evaluate(c, candles[i - 1], levels, atr, pending)
        average = float(volume[i - 19 : i + 1].mean()) if i >= 19 else None
        ratio = c.volume / average if average else None
        for kind, active in (
            ("zone", inside and not was_inside),
            ("confirmed", confirmed),
        ):
            if active:
                events.append(
                    {
                        "day": c.day,
                        "kind": kind,
                        "close": c.close,
                        "volume": c.volume,
                        "ratio": ratio,
                        "pattern": confirmed.name if kind == "confirmed" else None,
                    }
                )
        if confirmed and levels and i >= len(candles) - 252:
            stop = confirmed.candle.low - 0.1 * confirmed.atr
            plan = trade(
                c.close,
                stop,
                levels.poc,
                1.0 if currency == "EUR" else rates.get(c.day),
            )
            if plan:
                boxes.append({"day": c.day, **plan})
        bars.append(
            [
                c.day,
                c.open,
                c.high,
                c.low,
                c.close,
                c.volume,
                pending.name if pending else None,
                bool(confirmed),
            ]
        )

    older = profiles[-21] if len(profiles) >= 21 else None
    sma = float(close[-200:].mean()) if len(close) >= 200 else None
    trend = (
        bool(c.close > sma and levels.val > older.val)
        if sma and older and levels
        else None
    )
    performance = (
        (c.close / candles[-64].close - 1) * 100 if len(candles) >= 64 else None
    )
    result = {
        "day": c.day,
        "price": c.close,
        "bars": bars[-252:],
        "boxes": boxes,
        "performance": performance,
        "trend": trend,
        "sma": sma,
        "inside": inside,
        "ratio": ratio,
        "confirmed": bool(confirmed),
        "pattern": (confirmed or pending).name if confirmed or pending else None,
        "plan": None,
        "distance": None,
        "zone": None,
        "atr": atr,
    }
    if levels:
        top = levels.val + atr * 0.5
        result.update(
            zone={
                "top": top,
                "bottom": levels.val - atr * 0.5,
                "val": levels.val,
                "poc": levels.poc,
                "vah": levels.vah,
            },
            distance=(c.close - top) / c.close * 100,
        )
        # Vor einer Bestätigung nur eine explizit gekennzeichnete Modellrechnung.
        signal = confirmed or pending
        stop = (signal.candle.low - 0.1 * signal.atr) if signal else (c.low - 0.1 * atr)
        result["plan"] = trade(
            c.close, stop, levels.poc, 1.0 if currency == "EUR" else rates.get(c.day)
        )
    return result, events
