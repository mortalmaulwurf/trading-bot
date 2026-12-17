import os
import sqlite3
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from dashboard import briefing


class TestBriefing(unittest.TestCase):
    @patch.dict(os.environ, {"MORNING_REPORT": "1"})
    @patch.object(briefing.alerts, "enabled", return_value=True)
    @patch.object(briefing.alerts, "send", side_effect=[False, True])
    def test_schedule_retry_and_deduplication(self, send, enabled):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        for day, hour in [(6, 6), (8, 4), (8, 8)]:
            briefing.deliver(db, {}, {}, datetime(2026, 6, day, hour, tzinfo=UTC))
        send.assert_not_called()
        for hour in (5, 6, 7):
            briefing.deliver(db, {}, {}, datetime(2026, 6, 8, hour, tzinfo=UTC))
        self.assertEqual(send.call_count, 2)

    def test_market_and_picks(self):
        day = datetime(2026, 6, 8).date()
        base = {
            "day": day.isoformat(),
            "price": 10,
            "groups": ["Sector Universe"],
            "zone": {"bottom": 9, "poc": 11},
            "distance": 1,
            "ratio": 1.5,
        }
        spy = dict(
            base,
            groups=[],
            benchmark=True,
            sma=9,
            bars=[[0] * 5] * 50 + [[0, 0, 0, 0, 10]],
        )
        text = briefing.report(
            [
                spy,
                dict(base, symbol="ABC"),
                dict(base, symbol="DEF", confirmed=True),
                dict(base, symbol="XYZ", cached=True),
            ],
            day,
        )
        self.assertIn("Grün", text)
        self.assertLess(text.index("DEF"), text.index("ABC"))
        self.assertNotIn("XYZ", text)
