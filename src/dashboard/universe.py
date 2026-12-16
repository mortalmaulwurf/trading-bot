"""Loads config/sectors.yaml: sector ETFs, the stock universe per sector, zone and alert settings."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml

from ..config import CONFIG_DIR
from .zones import ZoneParams


@dataclass(frozen=True)
class Asset:
    symbol: str
    name: str
    kind: str                 # "benchmark", "etf" or "stock"
    sector: Optional[str]     # ETF symbol of the sector, None for the benchmark
    group: Optional[str] = None


@dataclass(frozen=True)
class AlertSettings:
    timeframes: tuple[str, ...] = ("1d", "1w")
    in_zone_requires_trend_ok: bool = True
    min_vol_ratio: float = 0.0


@dataclass(frozen=True)
class Universe:
    benchmark: str
    assets: list[Asset]
    zone: ZoneParams
    alerts: AlertSettings = field(default_factory=AlertSettings)

    def by_symbol(self) -> dict[str, Asset]:
        return {a.symbol: a for a in self.assets}


def load_universe(path: Optional[Path] = None) -> Universe:
    with open(path or CONFIG_DIR / "sectors.yaml", "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    benchmark = raw["benchmark"]
    assets = [Asset(benchmark, benchmark, "benchmark", None)]
    seen = {benchmark}
    for etf in raw["etfs"]:
        assets.append(Asset(etf["symbol"], etf["name"], "etf", etf["symbol"], etf.get("group")))
        seen.add(etf["symbol"])
    sectors = {e["symbol"] for e in raw["etfs"]}
    for sector, items in raw["universe"].items():
        if sector not in sectors:
            raise ValueError(f"Unknown sector {sector!r} in universe (not listed under etfs)")
        for item in items:
            if item["symbol"] in seen:
                continue
            seen.add(item["symbol"])
            assets.append(Asset(item["symbol"], item.get("name", item["symbol"]), "stock", sector))
    alerts = raw.get("alerts", {})
    return Universe(
        benchmark=benchmark,
        assets=assets,
        zone=ZoneParams(**raw.get("zone", {})),
        alerts=AlertSettings(
            timeframes=tuple(alerts.get("timeframes", ("1d", "1w"))),
            in_zone_requires_trend_ok=bool(alerts.get("in_zone_requires_trend_ok", True)),
            min_vol_ratio=float(alerts.get("min_vol_ratio", 0.0)),
        ),
    )
