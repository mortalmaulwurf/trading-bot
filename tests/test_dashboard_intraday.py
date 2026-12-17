import datetime as dt
import unittest
from unittest import mock

import pandas as pd

from dashboard import intraday

UTC = dt.UTC


def hourly(start_hour: int, count: int) -> pd.DataFrame:
    index = pd.date_range(
        dt.datetime(2026, 12, 16, start_hour, tzinfo=UTC), periods=count, freq="1h"
    )
    values = {"Open": 10.0, "High": 11.0, "Low": 9.0, "Close": 10.5, "Volume": 100.0}
    return pd.DataFrame(
        {key: [value] * count for key, value in values.items()}, index=index
    )


class FinishedBarsTest(unittest.TestCase):
    def test_running_hour_is_dropped(self):
        now = dt.datetime(2026, 12, 16, 17, 45, tzinfo=UTC)
        kept = intraday.finished(hourly(15, 4), now, intraday.STEPS["1h"])
        self.assertEqual(list(kept.index.hour), [15, 16])

    def test_four_hour_bucket_needs_all_hours_finished(self):
        now = dt.datetime(2026, 12, 16, 18, 30, tzinfo=UTC)
        finished_hours = intraday.finished(hourly(12, 8), now, intraday.STEPS["1h"])
        four = intraday.finished(
            intraday.resample_to_4h(finished_hours), now, intraday.STEPS["4h"]
        )
        self.assertEqual(list(four.index.hour), [12])


class BarsTest(unittest.TestCase):
    def test_rows_have_same_shape_as_daily_bars(self):
        result = intraday.rows(hourly(12, 1))
        self.assertEqual(len(result), 1)
        timestamp, o, high, low, close, volume, signal, confirmed = result[0]
        self.assertTrue(timestamp.startswith("2026-12-16T12:00"))
        self.assertEqual((o, high, low, close, volume), (10.0, 11.0, 9.0, 10.5, 100.0))
        self.assertIsNone(signal)
        self.assertFalse(confirmed)

    def test_result_is_cached_within_ttl(self):
        now = dt.datetime(2026, 12, 16, 18, 0, tzinfo=UTC)
        intraday._cache.clear()
        with mock.patch.object(
            intraday, "fetch_intraday", return_value=hourly(12, 4)
        ) as fetch:
            first = intraday.bars("TEST", "1h", now)
            second = intraday.bars("TEST", "1h", now + dt.timedelta(minutes=5))
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(first, second)

    def test_both_intervals_share_download_and_start_at_market_open(self):
        intraday._cache.clear()
        source = hourly(9, 7)
        source.index += pd.Timedelta(minutes=30)
        now = dt.datetime(2026, 12, 16, 16, 45, tzinfo=UTC)
        with mock.patch.object(
            intraday, "fetch_intraday", return_value=source
        ) as fetch:
            self.assertEqual(len(intraday.bars("HALF", "1h", now)), 7)
            four = intraday.bars("HALF", "4h", now)
        fetch.assert_called_once()
        self.assertEqual(len(four), 1)
        self.assertIn("T09:30", four[0][0])
        self.assertEqual(four[0][5], 400)

    def test_empty_result_can_be_retried(self):
        intraday._cache.clear()
        now = dt.datetime(2026, 12, 16, 18, tzinfo=UTC)
        with mock.patch.object(
            intraday, "fetch_intraday", side_effect=[pd.DataFrame(), hourly(12, 4)]
        ):
            self.assertFalse(intraday.bars("RETRY", "4h", now))
            self.assertEqual(len(intraday.bars("RETRY", "4h", now)), 1)

    def test_empty_download_returns_no_bars(self):
        intraday._cache.clear()
        with mock.patch.object(intraday, "fetch_intraday", return_value=pd.DataFrame()):
            result = intraday.bars(
                "EMPTY", "4h", dt.datetime(2026, 12, 16, 18, 0, tzinfo=UTC)
            )
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
