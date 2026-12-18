import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pandas as pd

from dashboard.quotes import QuoteFeed, display, fetch, latest, trading


class Prices(unittest.TestCase):
    def setUp(self):
        # US already observes daylight saving, Berlin does not.
        self.now = datetime(2026, 3, 16, 13, 42, tzinfo=UTC)
        self.daily = {"day": "2026-03-13", "price": 100.0}

    def test_session_boundaries(self):
        self.assertTrue(trading(self.now, "USD"))
        self.assertFalse(trading(self.now.replace(minute=34), "USD"))
        self.assertTrue(trading(self.now.replace(hour=8), "EUR"))
        self.assertFalse(trading(self.now.replace(hour=16, minute=45), "EUR"))
        self.assertFalse(trading(self.now - timedelta(days=1), "USD"))

    def test_ignores_premarket_incomplete_bars_and_unrelated_quotes(self):
        frame = pd.DataFrame(
            {"Close": [99, 101, 102, 103, 104]},
            index=pd.to_datetime(
                [
                    "2026-03-13 19:55",
                    "2026-03-16 13:25",
                    "2026-03-16 13:30",
                    "2026-03-16 13:35",
                    "2026-03-16 13:40",
                ],
                utc=True,
            ),
        )
        tick = latest(frame, self.now, "USD")
        result = display(self.daily, tick, self.now, "USD")
        self.assertEqual(result["price"], 103)
        self.assertAlmostEqual(result["change"], 3)
        self.assertEqual(result["asOf"], "2026-03-16T09:40-04:00")
        self.assertEqual(self.daily, {"day": "2026-03-13", "price": 100})
        missing = latest(frame.iloc[1:], self.now, "USD")
        self.assertIsNone(display(self.daily, missing, self.now, "USD")["change"])
        self.assertIsNone(latest(frame.iloc[:2], self.now, "USD"))
        self.assertIsNone(latest(frame, self.now + timedelta(hours=1), "USD"))

    def test_fallback_expiry_and_official_close(self):
        now = self.now
        tick = (108, now - timedelta(minutes=2), self.daily["day"])
        for moment in (now + timedelta(minutes=40), now + timedelta(days=1)):
            old = display(self.daily, tick, moment, "USD")
            self.assertIsNone(old["asOf"])
            self.assertIsNone(old["change"])
            self.assertEqual(old["price"], 100)
        closed = {
            "day": "2026-03-16",
            "price": 101,
            "bars": [[None] * 4 + [100], [None] * 4 + [101]],
        }
        result = display(closed, tick, now.replace(hour=21), "USD")
        self.assertAlmostEqual(result["change"], 1)
        self.assertEqual(result["price"], 101)
        self.assertIsNone(result["asOf"])

    def test_xetra_close_excludes_late_prices(self):
        frame = pd.DataFrame(
            {"Close": [25, 30]},
            index=pd.to_datetime(["2026-03-16 16:25", "2026-03-16 16:30"], utc=True),
        )
        tick = latest(frame, self.now.replace(hour=16), "EUR")
        self.assertEqual(tick[0], 25)
        self.assertEqual(tick[1].hour, 17)

    @patch("dashboard.quotes.fetch_intraday", side_effect=ValueError)
    def test_network_failure(self, request):
        self.assertIsNone(fetch("SPY", "USD"))
        request.assert_called_once_with("SPY", "5m", 7)


class SharedFeed(unittest.IsolatedAsyncioTestCase):
    @patch("dashboard.quotes.fetch")
    async def test_one_refresh_per_market_and_interval(self, fetch_price):
        now = datetime(2026, 3, 16, 8, 15, tzinfo=UTC)
        assets = {"SPY": {"currency": "USD"}, "SAP.DE": {"currency": "EUR"}}
        feed = QuoteFeed()
        fetch_price.return_value = (100, now, "2026-03-13")
        feed.request(assets, now)
        feed.request(assets, now)
        await feed.task
        feed.request(assets, now + timedelta(minutes=14))
        fetch_price.assert_called_once_with("SAP.DE", "EUR")
        self.assertIn("SAP.DE", feed.ticks)
        fetch_price.return_value = None
        feed.request(assets, now + timedelta(minutes=15))
        await feed.task
        self.assertEqual(fetch_price.call_count, 2)
        self.assertEqual(feed.ticks["SAP.DE"][0], 100)
