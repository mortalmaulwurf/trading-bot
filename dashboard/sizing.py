"""Lineares Modell eines Long-Knock-outs mit vorgegebenem Hebel beim Einstieg."""

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Sizing:
    capital_eur: float
    max_position_eur: float
    leverage: float
    certificate_ratio: float
    free_from_units: int | None
    risk_eur: float
    fees_eur: float
    spread_pct: float
    financing_eur: float | None
    min_crv: float

    @classmethod
    def load(cls):
        path = Path(__file__).resolve().parents[1] / "config/settings.yaml"
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
        risk = config["risk"]
        return cls(
            capital_eur=risk["total_capital_eur"],
            max_position_eur=risk["max_position_eur"],
            leverage=risk["max_leverage"],
            fees_eur=2 * risk["fee_per_order_eur"],
            spread_pct=risk["spread_pct"],
            **config["dashboard_risk"],
        )

    @property
    def fixed(self):
        return self.fees_eur + (self.financing_eur or 0.0)

    def __post_init__(self):
        if not all(
            isfinite(x) and x > 0
            for x in (
                self.capital_eur,
                self.max_position_eur,
                self.risk_eur,
                self.leverage,
                self.certificate_ratio,
                self.min_crv,
            )
        ) or not all(
            isfinite(x) and x >= 0
            for x in (self.fees_eur, self.spread_pct, self.financing_eur or 0)
        ):
            raise ValueError("Ungültige Risikoeinstellungen")
        if self.free_from_units is not None and self.free_from_units < 1:
            raise ValueError("Ungültige Stückgrenze")
        if self.fixed >= min(self.risk_eur, self.capital_eur):
            raise ValueError("Fixkosten verbrauchen das verfügbare Budget")


def trade(entry, stop, target, sizing: Sizing, eur_per_unit=1.0, ask_eur=None):
    """Basiswert in Kurswährung. Ganze Zertifikate, Risikobudget und Briefkurs in EUR."""
    if not 0 < stop < entry < target:
        return None
    plan = {
        "entry": entry,
        "stop": stop,
        "target": target,
        "crv": (target - entry) / (entry - stop),
        "net": None,
        "maximum": None,
        "ok": False,
        "eur_per_unit": eur_per_unit,
        "certificate_ratio": sizing.certificate_ratio,
        "certificates": None,
        "unit_eur": None,
        "stake_eur": None,
        "loss_eur": None,
        "reward_eur": None,
        "costs_eur": None,
        "fees_eur": None,
        "exposure_eur": None,
        "quoted": ask_eur is not None,
        "leverage": None,
        "capped": False,
    }
    if eur_per_unit is None or eur_per_unit <= 0 or not isfinite(eur_per_unit):
        return {**plan, "reason": "fx"}
    # Ein Punkt im Basiswert verändert den Zertifikatspreis um delta Euro.
    # Modell ohne Währungssicherung, konstanter Wechselkurs bis zum Ausstieg.
    delta = Decimal(str(sizing.certificate_ratio)) * Decimal(str(eur_per_unit))
    base, low, high = (Decimal(str(value)) for value in (entry, stop, target))
    unit = (
        Decimal(str(ask_eur))
        if ask_eur is not None
        else base * delta / Decimal(str(sizing.leverage))
    )
    downside = (base - low) * delta
    if unit <= downside:
        return {**plan, "reason": "stop"}
    spread = unit * Decimal(str(sizing.spread_pct)) / 100
    # Beide Gebührentarife prüfen. Bei einer Stückgrenze kann eine größere
    # Position wegen des wegfallenden Zuschlags ins Risikobudget passen.
    for fees in (0, sizing.fees_eur):
        fixed = Decimal(str(fees)) + Decimal(str(sizing.financing_eur or 0))
        cash = Decimal(str(sizing.capital_eur)) - fixed
        risk = Decimal(str(sizing.risk_eur)) - fixed
        by_cash = min(
            cash // (unit + spread), Decimal(str(sizing.max_position_eur)) // unit
        )
        by_risk = risk // (downside + spread)
        count = min(by_cash, by_risk)
        if sizing.free_from_units and count >= sizing.free_from_units:
            break
    plan.update(
        unit_eur=float(unit),
        leverage=float(base * delta / unit),
        certificates=int(count),
        capped=by_cash < by_risk,
    )
    if not count:
        return {**plan, "reason": "budget"}
    costs = fixed + count * spread
    loss = count * downside + costs
    reward = count * (high - base) * delta - costs
    net = reward / loss
    # Grenze für das CRV bei dieser Stückzahl und unveränderten Modellkosten.
    m = Decimal(str(sizing.min_crv))
    maximum = (high + m * low) / (1 + m) - costs / (count * delta)
    plan.update(
        maximum=float(maximum) if maximum > low else None,
        net=float(net),
        ok=net >= m,
        stake_eur=float(count * unit),
        exposure_eur=float(count * base * delta),
        loss_eur=float(loss),
        reward_eur=float(reward),
        costs_eur=float(costs),
        fees_eur=fees,
    )
    return plan
