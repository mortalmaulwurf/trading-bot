"""Preiszonen (Bauplan Baustein 2): zwei Volumenprofile, verankerte VWAP, 30-Wochen-Linie.

Profile: (a) laufendes Kalenderjahr, (b) letzte Bewegung = ab dem tiefsten Tief der
letzten ``MOVE_LOOKBACK_BARS`` Handelstage (Festlegung vor dem Test, nicht nachjustieren).
Alle Level werden berechnet und nach Abstand zum Kurs sortiert. Es werden keine Orders erzeugt.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from .volume_profile import compute_volume_profile

MOVE_LOOKBACK_BARS = 126  # about 6 months of trading days
BINS = 30
VALUE_AREA_PCT = 70.0
MIN_PROFILE_BARS = 20


@dataclass(frozen=True)
class Level:
    name: str
    price: float


@dataclass(frozen=True)
class Zones:
    close: float
    move_start: pd.Timestamp
    levels: list[Level]  # sorted by price, ascending

    def below(self) -> list[Level]:
        return sorted((l for l in self.levels if l.price < self.close), key=lambda l: -l.price)

    def above(self) -> list[Level]:
        return sorted((l for l in self.levels if l.price >= self.close), key=lambda l: l.price)


def anchored_vwap(df: pd.DataFrame) -> float:
    typical = (df["High"] + df["Low"] + df["Close"]) / 3
    vol = df["Volume"].where(df["Volume"] > 0, 0.0)
    if vol.sum() <= 0:
        raise ValueError("Kein Volumen für VWAP")
    return float((typical * vol).sum() / vol.sum())


def move_start(daily: pd.DataFrame) -> pd.Timestamp:
    """Date of the lowest low within the last MOVE_LOOKBACK_BARS bars."""
    return daily["Low"].iloc[-MOVE_LOOKBACK_BARS:].idxmin()


def _profile_levels(df: pd.DataFrame, prefix: str) -> list[Level]:
    if len(df) < MIN_PROFILE_BARS:
        return []
    p = compute_volume_profile(df, bins=BINS, value_area_pct=VALUE_AREA_PCT)
    return [Level(f"{prefix} VAL", p.val), Level(f"{prefix} POC", p.poc), Level(f"{prefix} VAH", p.vah)]


def compute_zones(daily: pd.DataFrame) -> Zones:
    """Zones from daily OHLCV (needs 30 weeks of history for the moving average)."""
    if len(daily) < 150:
        raise ValueError("Zu wenig Historie für Preiszonen (mindestens 150 Tageskerzen)")
    close = float(daily["Close"].iloc[-1])
    year_df = daily[daily.index.year == daily.index[-1].year]
    start = move_start(daily)
    move_df = daily[daily.index >= start]

    levels = _profile_levels(year_df, "Jahr") + _profile_levels(move_df, "Seit Tief")
    if len(move_df) >= MIN_PROFILE_BARS:
        levels.append(Level("AVWAP", round(anchored_vwap(move_df), 4)))
    weekly_close = daily["Close"].resample("W-FRI").last().dropna()
    if len(weekly_close) >= 30:
        levels.append(Level("30-W-Linie", float(weekly_close.rolling(30).mean().iloc[-1])))

    levels = [Level(l.name, round(l.price, 4)) for l in levels]
    return Zones(close=close, move_start=start, levels=sorted(levels, key=lambda l: l.price))


def nearest_below(zones: Zones) -> Optional[Level]:
    below = zones.below()
    return below[0] if below else None


def format_zones(symbol: str, zones: Zones) -> str:
    lines = [f"{symbol}: Kurs {zones.close:.2f} (Bewegung seit {zones.move_start:%d.%m.%Y})"]
    for l in sorted(zones.levels, key=lambda l: -l.price):
        dist = l.price / zones.close - 1
        lines.append(f"  {l.name:<11}{l.price:>10.2f}  {dist:+.1%}")
    return "\n".join(lines)
