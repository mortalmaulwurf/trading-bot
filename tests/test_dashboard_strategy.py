import unittest
from dataclasses import replace

import numpy as np
import pandas as pd

from dashboard.sizing import Sizing, trade
from dashboard.strategy import (
    Candle,
    Profile,
    analyze,
    atr14,
    evaluate,
    pattern,
    profile,
)


class StrategyTests(unittest.TestCase):
    sizing = Sizing.load()
    levels = Profile(100, 110, 115)
    prev = Candle("2026-04-01", 104, 106, 101, 102, 300)
    hammer = Candle("2026-04-02", 101, 103, 99, 102, 200)

    def signal(self):
        inside, signal, confirmed = evaluate(
            self.hammer, self.prev, self.levels, 2, None
        )
        self.assertTrue(inside)
        self.assertEqual(signal.name, "Hammer")
        self.assertIsNone(confirmed)
        return signal

    def test_inclusive_zone_edges_and_wick(self):
        for low, close, expected in [
            (101, 104, True),
            (101.01, 104, False),
            (97, 99, True),
            (97, 98.99, False),
        ]:
            c = Candle("2026-04-02", 103, 105, low, close, 100)
            self.assertEqual(evaluate(c, self.prev, self.levels, 2, None)[0], expected)

    def test_confirmation_only_on_next_strict_close(self):
        signal = self.signal()
        for close in (101, 103, 103.01):
            c = Candle("2026-04-03", 102, 105, 101, close, 100)
            _, pending, confirmed = evaluate(c, self.hammer, self.levels, 3, signal)
            self.assertIsNone(pending)
            self.assertEqual(confirmed, signal if close > 103 else None)
            late = Candle("2026-04-06", 106, 108, 105, 107, 100)
            self.assertIsNone(evaluate(late, c, self.levels, 3, pending)[2])

    def test_replacement_and_pattern_priority(self):
        engulf = Candle("2026-04-02", 102, 105, 101, 104, 300)
        self.assertEqual(pattern(engulf, self.prev), "Bullisches Engulfing")
        key = Candle("2026-04-03", 101, 108, 98, 107, 100)
        _, pending, confirmed = evaluate(
            key, self.hammer, self.levels, 2, self.signal()
        )
        self.assertEqual(pending.name, "Key Reversal")
        self.assertIsNone(confirmed)

    def test_atr_true_range_and_wilder_seed(self):
        gap = Candle("2026-04-03", 108, 110, 107, 109, 200)
        values = list(atr14([self.hammer] * 14 + [gap]))
        self.assertIsNone(values[12])
        self.assertEqual(values[13], 4)
        self.assertAlmostEqual(values[14], (13 * 4 + 8) / 14)

    def test_hlc3_binning_and_upward_tie(self):
        prices = np.array([0.5, 1.5, 2.5])
        self.assertEqual(profile([0], [3], prices, [2, 4, 2], 3), Profile(1, 1.5, 3))
        self.assertIsNone(profile([0], [3], prices, [0, 0, 0], 3))

    def test_leverage_does_not_require_a_whole_share(self):
        plan = trade(100, 97, 112, self.sizing)
        expensive = trade(1000, 970, 1120, self.sizing)
        self.assertEqual(self.sizing.capital_eur, 2000)
        self.assertEqual(self.sizing.leverage, 2)
        self.assertEqual(self.sizing.risk_eur, 15)
        self.assertEqual(plan["stake_eur"], 200)
        self.assertEqual(expensive["stake_eur"], 200)
        self.assertEqual(plan["exposure_eur"], 400)
        self.assertEqual(plan["loss_eur"], 15)
        self.assertEqual(plan["reward_eur"], 45)
        self.assertEqual(plan["net"], 3)
        self.assertNotIn("qty", plan)
        self.assertIsNone(trade(102, 100, 102, self.sizing))
        self.assertEqual(expensive["certificates"], 4)
        self.assertEqual(plan["certificates"], 40)
        self.assertEqual(trade(100, 49, 110, self.sizing)["reason"], "stop")
        self.assertEqual(trade(10000, 9700, 11200, self.sizing)["reason"], "budget")

    def test_caps_and_costs(self):
        capped = trade(100, 99, 110, self.sizing)
        self.assertEqual(capped["stake_eur"], 300)
        self.assertTrue(capped["capped"])
        self.assertEqual(capped["loss_eur"], 9.5)
        small = trade(100, 99, 110, replace(self.sizing, capital_eur=100))
        self.assertLessEqual(small["stake_eur"] + small["costs_eur"], 100)
        financed = trade(100, 97, 112, replace(self.sizing, financing_eur=1))
        self.assertLess(financed["stake_eur"], 200)
        self.assertLessEqual(financed["loss_eur"], 15)
        self.assertLess(financed["net"], 3)
        with self.assertRaises(ValueError):
            replace(self.sizing, financing_eur=13)

    def test_maximum_entry_for_fixed_units_and_costs(self):
        plan = trade(100, 97, 112, self.sizing)
        entry = plan["maximum"]
        qty = plan["certificates"] * self.sizing.certificate_ratio
        costs = plan["costs_eur"]
        self.assertAlmostEqual(
            ((112 - entry) * qty - costs) / ((entry - 97) * qty + costs), 2
        )
        self.assertIsNone(trade(100, 99.99, 100.01, self.sizing)["maximum"])

    def test_fx_price_and_ratio(self):
        self.assertEqual(trade(100, 97, 112, self.sizing, None)["reason"], "fx")
        usd = trade(100, 97, 112, self.sizing, 0.8)
        self.assertEqual(usd["unit_eur"], 4)
        self.assertEqual(usd["certificates"], 50)
        self.assertEqual(usd["loss_eur"], 15)
        quote = trade(100, 97, 112, self.sizing, 0.8, 5)
        self.assertEqual(quote["leverage"], 1.6)
        self.assertEqual(quote["certificates"], 49)
        self.assertAlmostEqual(quote["stake_eur"], 245)
        other = trade(100, 97, 112, replace(self.sizing, certificate_ratio=0.01))
        self.assertEqual(other["certificates"], 400)
        self.assertEqual(other["loss_eur"], 15)

    def test_long_knockout_must_be_below_stop(self):
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import patch

        from dashboard.app import Certificate, app, estimate

        plan = trade(100, 97, 112, self.sizing)
        scanner = SimpleNamespace(sizing=self.sizing, quotes={"TEST": {"plan": plan}})
        with patch.object(app.state, "scanner", scanner, create=True):
            for barrier in (97, 99, 101, 96, None):
                product = Certificate(
                    symbol="TEST", ratio=0.1, spread_pct=0.5, barrier=barrier
                )
                result = asyncio.run(estimate(product))
                if barrier is not None and barrier >= 97:
                    self.assertEqual(result["reason"], "barrier")
                    self.assertNotIn("certificates", result)
                else:
                    self.assertEqual(result["certificates"], plan["certificates"])
        self.assertNotIn("reason", plan)

    def test_surcharge_uses_certificate_count(self):
        for limit, qty, charge in [(249.5, 499, 2), (250, 500, 0)]:
            sizing = replace(self.sizing, max_position_eur=limit)
            plan = trade(10, 9.9, 11, sizing)
            self.assertEqual(plan["certificates"], qty)
            self.assertEqual(plan["fees_eur"], charge)
        manual = trade(
            10, 9.9, 11, replace(self.sizing, free_from_units=None, fees_eur=3)
        )
        self.assertEqual(manual["fees_eur"], 3)

    def test_full_series(self):
        rows = [[100, 102, 98, 100, 400]] * 200 + [
            [104, 106, 101, 102, 300],
            [101, 103, 98, 102, 200],
            [103, 106, 102, 104, 500],
        ]
        frame = pd.DataFrame(
            rows,
            columns=["Open", "High", "Low", "Close", "Volume"],
            index=pd.bdate_range("2025-01-01", periods=len(rows)),
        )
        data, events = analyze(frame, self.sizing)
        self.assertTrue(data["confirmed"])
        self.assertAlmostEqual(data["performance"], 4)
        self.assertEqual(events[-1]["kind"], "confirmed")
        self.assertEqual(data["distance"], (104 - data["zone"]["top"]) / 104 * 100)
        self.assertFalse(data["trend"])
        self.assertIsNone(data["plan"])  # POC unter dem Einstieg

    def test_confirmed_plan_uses_signal_low_and_signal_atr(self):
        # Zwei Preiscluster, POC oben und VAL am unteren Cluster.
        rows = (
            [[109, 111, 107, 109, 600]] * 140
            + [[100, 102, 98, 100, 400]] * 60
            + [
                [104, 106, 101, 102, 300],
                [101, 103, 98, 102, 200],
                [103, 108, 102, 104, 500],
            ]
        )
        frame = pd.DataFrame(
            rows,
            columns=["Open", "High", "Low", "Close", "Volume"],
            index=pd.bdate_range("2025-01-01", periods=len(rows)),
        )
        before, _ = analyze(frame.iloc[:-1], self.sizing)
        data, events = analyze(frame, self.sizing)
        self.assertTrue(data["confirmed"])
        self.assertAlmostEqual(data["plan"]["stop"], 98 - before["atr"] * 0.1)
        self.assertEqual(data["plan"]["target"], data["zone"]["poc"])
        self.assertEqual(data["plan"]["entry"], 104)
        self.assertLessEqual(data["plan"]["loss_eur"], 15)
        self.assertEqual(data["boxes"][-1]["stake_eur"], data["plan"]["stake_eur"])
        self.assertEqual(
            [event["kind"] for event in events[-2:]], ["zone", "confirmed"]
        )
