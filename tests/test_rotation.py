import os
import sqlite3
import unittest
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

from dashboard import briefing, rotation

FRIDAY = date(2026, 12, 18)


def asset(symbol, before=0, latest=0):
    bars = [
        [(FRIDAY - timedelta(days=i)).isoformat(), 0, 0, 0, 100]
        for i in reversed(range(58))
    ]
    bars[-22][4] = 100 + before
    bars[-1][4] = (100 + before) * (1 + latest / 100)
    return {
        "symbol": symbol,
        "groups": [] if symbol == "SPY" else ["Sector ETFs"],
        "benchmark": symbol == "SPY",
        "bars": bars,
        "day": FRIDAY.isoformat(),
        "price": bars[-1][4],
    }


class RotationTests(unittest.TestCase):
    def test_change_in_relative_performance(self):
        assets = [
            asset("SPY", 1, 2),
            asset("XLK", 2, 5),
            asset("XLU", -4, 0),
            asset("XLV", 5, 3),
            asset("XLY", 0, -2),
            asset("XLF", 1, 2),
        ]
        values = rotation.rotations(assets, FRIDAY)
        for ticker, x, y, phase in [
            ("XLK", 3, 2, "Führend"),
            ("XLU", -2, 3, "Aufholend"),
            ("XLV", 1, -3, "Nachlassend"),
            ("XLY", -4, -3, "Schwach"),
            ("XLF", 0, 0, "Neutral"),
        ]:
            item = values[ticker]
            self.assertEqual(len(item["path"]), 4)
            self.assertEqual(item["path"][-1], (x, y))
            self.assertEqual(item["phase"], phase)
            self.assertEqual(item["bonus"], int(y > 0))

    def test_common_closes_and_freshness(self):
        spy, etf = asset("SPY"), asset("XLK", 1, 3)
        rows = [spy, etf]
        self.assertFalse(rotation.rotations(rows, FRIDAY + timedelta(days=5)))
        self.assertFalse(rotation.rotations([etf], FRIDAY))
        self.assertFalse(rotation.rotations([spy, dict(etf, cached=True)], FRIDAY))
        self.assertFalse(rotation.rotations([spy, dict(etf, day="2026-12-17")], FRIDAY))
        etf["bars"] = etf["bars"][-43:]
        self.assertEqual(rotation.rotations(rows, FRIDAY)["XLK"]["path"], [(3, 2)])
        spy["bars"][-2][4] = None
        self.assertFalse(rotation.rotations(rows, FRIDAY))
        self.assertIsNone(rotation.weekly_report(rows, FRIDAY))

    def test_morning_report_keeps_same_five(self):
        stocks = [
            {
                "symbol": letter,
                "groups": ["Sector Universe"],
                "price": 100,
                "day": FRIDAY.isoformat(),
                "zone": {"bottom": 99, "poc": 110},
                "distance": i / 2,
                "etf": "XLK" if letter in "CEF" else "XLV",
                "confirmed": letter == "A",
                "trend": letter == "B",
            }
            for i, letter in enumerate("ABCDEF")
        ]
        sectors = [asset("SPY"), asset("XLK", 0, 1), asset("XLV", 0, -1)]

        def symbols(rows):
            return [line[0] for line in briefing.report(rows, FRIDAY).splitlines()[4:]]

        self.assertEqual(symbols(stocks), list("ABCDE"))
        self.assertEqual(symbols(stocks + sectors), list("ABCED"))

    @patch.dict(os.environ, {"WEEKLY_ROTATION": "0", "MORNING_REPORT": "1"})
    @patch.object(briefing.alerts, "enabled", return_value=True)
    @patch.object(briefing.alerts, "send", return_value=True)
    def test_sunday_is_opt_in_and_sent_once(self, send, enabled):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        assets = {a["symbol"]: a for a in [asset("SPY"), asset("XLK", 0, 2)]}
        sunday = datetime(2026, 12, 20, 17, tzinfo=UTC)
        briefing.deliver(db, assets, {}, sunday)
        os.environ["WEEKLY_ROTATION"] = "1"
        for hour in (15, 20):
            briefing.deliver(db, assets, {}, sunday.replace(hour=hour))
        briefing.deliver(db, {}, {}, sunday)
        send.assert_not_called()
        for hour in (16, 19):
            briefing.deliver(db, assets, {}, sunday.replace(hour=hour))
        send.assert_called_once()
        self.assertIn("XLK · +2,00 · Führend", send.call_args.args[0])
