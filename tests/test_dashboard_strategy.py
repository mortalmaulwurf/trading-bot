import unittest

import numpy as np
import pandas as pd

from dashboard.strategy import (
    Candle,
    Profile,
    analyze,
    atr14,
    evaluate,
    pattern,
    profile,
    trade,
)


class StrategyTests(unittest.TestCase):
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

    def test_euro_risk_fees_and_missing_fx(self):
        plan = trade(102, 100, 110, 0.8)
        self.assertEqual(plan["qty"], 8)
        self.assertAlmostEqual(plan["net"], (8 * 8 * 0.8 - 2) / (8 * 2 * 0.8 + 2))
        self.assertAlmostEqual(plan["maximum"], (110 * 13 + 32 * 100) / 45)
        self.assertIsNone(trade(102, 100, 110, None)["qty"])
        self.assertIsNone(trade(102, 100, 102, 1))
        self.assertFalse(trade(102, 80, 110, 1)["ok"])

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
        data, events = analyze(frame, {})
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
        before, _ = analyze(frame.iloc[:-1], {})
        day = frame.index[-1].date().isoformat()
        data, events = analyze(frame, {day: 0.91})
        self.assertTrue(data["confirmed"])
        self.assertAlmostEqual(data["plan"]["stop"], 98 - before["atr"] * 0.1)
        self.assertEqual(data["plan"]["target"], data["zone"]["poc"])
        self.assertEqual(data["plan"]["entry"], 104)
        self.assertEqual(data["plan"]["qty"], 2)
        self.assertEqual(
            [event["kind"] for event in events[-2:]], ["zone", "confirmed"]
        )

    def test_euro_positions_do_not_require_or_apply_fx(self):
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
        euro, _ = analyze(frame, {}, "EUR")
        rates = {euro["day"]: 0.65}
        usd, _ = analyze(frame, rates, "USD")
        self.assertEqual(euro["plan"]["qty"], 2)
        self.assertEqual(euro["boxes"][-1]["qty"], 2)
        self.assertEqual(usd["plan"]["qty"], 3)
        self.assertEqual(analyze(frame, rates, "EUR")[0]["plan"], euro["plan"])
