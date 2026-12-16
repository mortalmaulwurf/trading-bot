import unittest

import numpy as np
import pandas as pd

from src.dashboard.sectors import BARS_3M, performance, rotation_summary, sector_table


def _series(total_return: float, n: int = 100) -> pd.Series:
    return pd.Series(np.linspace(100, 100 * (1 + total_return), n))


class SectorsTest(unittest.TestCase):
    def test_performance_needs_enough_history(self):
        self.assertIsNone(performance(pd.Series([1.0, 2.0]), 63))
        s = pd.Series(np.arange(1.0, 101.0))
        self.assertAlmostEqual(performance(s, 10), (100 / 90 - 1) * 100)

    def test_rotation_is_zero_sum_and_flags_leaders(self):
        closes = {"SPY": _series(0.05)}
        etfs = []
        for sym, grp, ret in [("A", "offensiv", 0.30), ("B", "offensiv", -0.20), ("C", "defensiv", 0.02), ("D", "defensiv", 0.01)]:
            closes[sym] = _series(ret)
            etfs.append({"symbol": sym, "name": sym, "group": grp})
        rows = sector_table(closes, etfs, "SPY")
        self.assertAlmostEqual(sum(r["rotation"] for r in rows), 0.0, places=9)
        summary = rotation_summary(rows, performance(closes["SPY"], BARS_3M))
        self.assertEqual(summary["leaders"][0], "A")
        self.assertEqual(summary["laggards"][0], "B")
        self.assertIsNotNone(summary["mood"])

    def test_missing_etf_is_skipped(self):
        rows = sector_table({"SPY": _series(0.1)}, [{"symbol": "X", "name": "X", "group": None}], "SPY")
        self.assertEqual(rows, [])

    def test_risk_on_mood(self):
        closes = {"SPY": _series(0.05), "A": _series(0.20), "D": _series(0.00)}
        etfs = [{"symbol": "A", "name": "A", "group": "offensiv"}, {"symbol": "D", "name": "D", "group": "defensiv"}]
        summary = rotation_summary(sector_table(closes, etfs, "SPY"), 5.0)
        self.assertEqual(summary["mood"]["label"], "Risiko-an")


if __name__ == "__main__":
    unittest.main()
