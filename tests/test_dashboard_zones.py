import unittest

import numpy as np
import pandas as pd

from src.dashboard.zones import ZoneParams, analyze, profile_levels, trade_plan


def _range_series(n: int = 160) -> pd.DataFrame:
    idx = pd.bdate_range("2026-01-01", periods=n)
    close = 105 + 4 * np.sin(np.linspace(0, 12, n))
    return pd.DataFrame(
        {"Open": close, "High": close + 1, "Low": close - 1, "Close": close, "Volume": 1000.0}, index=idx
    )


def _append(df: pd.DataFrame, o: float, h: float, l: float, c: float, v: float) -> pd.DataFrame:
    row = pd.DataFrame(
        {"Open": [o], "High": [h], "Low": [l], "Close": [c], "Volume": [v]}, index=[df.index[-1] + pd.offsets.BDay()]
    )
    return pd.concat([df, row])


class ProfileTest(unittest.TestCase):
    def test_poc_sits_where_volume_is(self):
        n = 50
        high = np.full(n, 101.0)
        low = np.full(n, 99.0)
        close = np.full(n, 100.0)
        volume = np.full(n, 10.0)
        high[0], low[0], close[0], volume[0] = 121.0, 119.0, 120.0, 1.0   # one thin outlier bar sets the range
        val, poc, vah = profile_levels(high, low, close, volume, rows=20, va_pct=70)
        self.assertLess(val, poc)
        self.assertLess(poc, vah)
        self.assertAlmostEqual(poc, 100.0, delta=1.5)

    def test_no_range_or_no_volume_gives_none(self):
        flat = np.full(10, 5.0)
        self.assertIsNone(profile_levels(flat, flat, flat, np.full(10, 1.0), 10, 70))
        self.assertIsNone(profile_levels(flat + 1, flat - 1, flat, np.zeros(10), 10, 70))


class TradePlanTest(unittest.TestCase):
    def test_numbers_match_pine_formulas(self):
        p = ZoneParams()  # risk 15, fees 2, min CRV 2
        plan = trade_plan(entry=100.0, stop=95.0, target=115.0, atr_sig=1.0, p=p)
        self.assertAlmostEqual(plan["crv"], 3.0)
        crv_fee = (2.0 * 15 + 2) / (15 - 2)
        self.assertAlmostEqual(plan["max_entry"], (115 + crv_fee * 95) / (1 + crv_fee))
        self.assertEqual(plan["qty"], 2)
        self.assertAlmostEqual(plan["net_crv"], (2 * 15 - 2) / (2 * 5 + 2))
        self.assertTrue(plan["ok"])

    def test_rejects_unusable_setups(self):
        p = ZoneParams()
        self.assertIsNone(trade_plan(100.0, 105.0, 115.0, 1.0, p))   # stop above entry
        self.assertIsNone(trade_plan(100.0, 95.0, 99.0, 1.0, p))     # target below entry

    def test_too_wide_stop_gives_zero_quantity(self):
        plan = trade_plan(100.0, 80.0, 140.0, 1.0, ZoneParams())
        self.assertEqual(plan["qty"], 0)
        self.assertFalse(plan["ok"])


class AnalyzeTest(unittest.TestCase):
    def test_too_little_data(self):
        self.assertIsNone(analyze(_range_series(50)))

    def test_hammer_then_confirmation(self):
        df = _range_series()
        zone = analyze(df)["zone"]
        mid = (zone["top"] + zone["bottom"]) / 2
        with_hammer = _append(df, mid + 0.3, mid + 0.5, mid - 2.0, mid + 0.4, 3000)
        res = analyze(with_hammer)
        self.assertEqual(res["status"], 2)
        self.assertEqual(res["signals"][-1]["kind"], "reversal")
        self.assertGreater(res["signals"][-1]["vol_ratio"], 2.0)
        self.assertAlmostEqual(res["pending"]["trigger"], mid + 0.5, places=1)

        confirmed = analyze(_append(with_hammer, mid + 0.4, mid + 2.5, mid + 0.3, mid + 2.0, 2500))
        self.assertEqual(confirmed["status"], 3)
        self.assertEqual(confirmed["signals"][-1]["kind"], "confirmed")

    def test_close_below_reversal_low_cancels_pending(self):
        df = _range_series()
        zone = analyze(df)["zone"]
        mid = (zone["top"] + zone["bottom"]) / 2
        hammer = _append(df, mid + 0.3, mid + 0.5, mid - 2.0, mid + 0.4, 3000)
        failed = analyze(_append(hammer, mid, mid + 0.1, mid - 4.0, mid - 3.5, 2000))
        self.assertIsNone(failed["pending"])
        self.assertNotEqual(failed["status"], 3)

    def test_volume_requirement_blocks_weak_reversal(self):
        df = _range_series()
        zone = analyze(df)["zone"]
        mid = (zone["top"] + zone["bottom"]) / 2
        weak = _append(df, mid + 0.3, mid + 0.5, mid - 2.0, mid + 0.4, 500)
        self.assertEqual(analyze(weak)["status"], 2)                                   # Pine default: volume only reported
        self.assertNotEqual(analyze(weak, ZoneParams(need_volume=True))["status"], 2)  # volume required: no signal


if __name__ == "__main__":
    unittest.main()
