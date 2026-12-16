import os
import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, datetime
from unittest.mock import patch

import pandas as pd

from dashboard import alerts
from dashboard.market import completed, watchlists


@patch.dict(os.environ, {}, clear=True)
class AlertTests(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(sqlite3.connect(":memory:")))
        alerts.init(self.db)
        self.asset = {"symbol": "EX", "name": "Beispiel", "currency": "USD"}
        self.event = {
            "kind": "zone",
            "volume": 1500,
            "ratio": 1.5,
            "close": 10,
            "day": "2026-04-02",
        }

    def enable(self):
        os.environ.update(TELEGRAM_CHAT_ID="test", TELEGRAM_BOT_TOKEN="test")

    def record(self):
        alerts.record(self.db, self.asset, {"day": self.event["day"]}, [self.event])

    def history(self):
        return alerts.history(self.db, ["EX"])

    def test_disabled_stays_local(self):
        self.record()
        self.enable()
        self.record()
        with patch.object(alerts, "send") as send:
            alerts.deliver(self.db, ["EX"])
            send.assert_not_called()
        self.assertEqual(self.history()[0]["status"], "local")

    def test_first_scan_and_retries(self):
        self.enable()
        previous = {**self.event, "day": "2026-03-30"}
        alerts.record(
            self.db, self.asset, {"day": self.event["day"]}, [previous, self.event]
        )
        with patch.object(alerts, "send", side_effect=[False, True]) as send:
            alerts.deliver(self.db, ["EX"])
            self.assertEqual(
                [e["status"] for e in self.history()], ["pending", "history"]
            )
            self.record()
            alerts.deliver(self.db, ["EX"])
            self.record()
            alerts.deliver(self.db, ["EX"])
            self.assertEqual(send.call_count, 2)
            self.assertIn("1,50 × 20-Tage-Schnitt", send.call_args.args[0])
            self.assertEqual(self.history()[0]["status"], "sent")

    def test_catch_up_after_downtime(self):
        self.enable()
        self.record()
        confirmed = {
            **self.event,
            "kind": "confirmed",
            "day": "2026-04-03",
            "pattern": "Hammer",
        }
        alerts.record(self.db, self.asset, {"day": "2026-04-08"}, [confirmed])
        self.assertEqual(self.history()[0]["status"], "pending")
        self.assertIn("Umkehr bestätigt (Hammer)", self.history()[0]["text"])

    def test_transport_error_is_not_logged(self):
        self.enable()
        with (
            patch("dashboard.alerts.http.client.HTTPSConnection") as client,
            self.assertNoLogs(),
        ):
            client.return_value.request.side_effect = OSError(
                os.environ["TELEGRAM_BOT_TOKEN"]
            )
            self.assertFalse(alerts.send("Alarm"))

    def test_regular_close_in_new_york(self):
        dates = pd.date_range("2026-03-09", periods=3, tz="America/New_York")
        frame = pd.DataFrame({"Close": [10, 20, 30]}, index=dates)
        self.assertEqual(
            len(completed(frame, datetime(2026, 3, 10, 20, 14, tzinfo=UTC))), 1
        )
        self.assertEqual(
            len(completed(frame, datetime(2026, 3, 10, 20, 15, tzinfo=UTC))), 2
        )

    def test_lists_present(self):
        self.assertEqual(
            {name for asset in watchlists().values() for name in asset["groups"]},
            {"Sector ETFs", "Sector Universe"},
        )

    def test_xetra_and_us_close_at_different_times(self):
        for day, utc_hour in (("2026-03-10", 16), ("2026-07-14", 15)):
            frame = pd.DataFrame(
                {"Close": [10, 20]},
                index=pd.bdate_range(end=day, periods=2, tz="Europe/Berlin"),
            )
            now = datetime.fromisoformat(day).replace(
                hour=utc_hour, minute=45, tzinfo=UTC
            )
            self.assertEqual(len(completed(frame, now.replace(minute=44), "EUR")), 1)
            self.assertEqual(len(completed(frame, now, "EUR")), 2)
            self.assertEqual(len(completed(frame, now, "USD")), 1)

    def test_benchmark_and_sector_assignments(self):
        assets = watchlists()
        self.assertEqual(len(assets), 67)
        self.assertEqual([s for s, a in assets.items() if a["benchmark"]], ["SPY"])
        self.assertEqual(assets["SPY"]["groups"], [])
        self.assertEqual(sum(a["currency"] == "EUR" for a in assets.values()), 13)
        self.assertEqual(assets["SAP.DE"]["currency"], "EUR")
        self.assertEqual(assets["BRK-B"]["currency"], "USD")
        for style, tickers in {
            "Offensiv": "XLK XLC XLY",
            "Zyklisch": "XLE XLF XLI XLB XLRE",
            "Defensiv": "XLP XLV XLU",
        }.items():
            for etf in tickers.split():
                self.assertEqual(assets[etf]["style"], style)
                stocks = [
                    a
                    for a in assets.values()
                    if a["etf"] == etf and "Sector Universe" in a["groups"]
                ]
                self.assertEqual(len(stocks), 5)
                self.assertTrue(
                    all(
                        a["style"] == style and a["sector"] == assets[etf]["sector"]
                        for a in stocks
                    )
                )
