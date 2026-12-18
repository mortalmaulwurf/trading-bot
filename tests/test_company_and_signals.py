import json
import sqlite3
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from dashboard import alerts, fundamentals, preferences, push


class CompanyTest(unittest.TestCase):
    def setUp(self):
        periods = pd.to_datetime(["2025-12-31", "2024-12-31"])
        self.income = pd.DataFrame(
            [[50, 40], [5, -2]],
            index=["Operating Revenue", "Net Income"],
            columns=periods,
        )
        self.cash = pd.DataFrame([[None, 3]], index=["Free Cash Flow"], columns=periods)
        self.balance = pd.DataFrame(
            [[10, 9], [15, 2], [9, 8]],
            index=["Total Debt", "Cash And Cash Equivalents", "Stockholders Equity"],
            columns=periods,
        )

    def report(self, sector="XLK"):
        return fundamentals.figures(
            self.income, self.cash, self.balance, "USD", sector, date(2026, 1, 1)
        )

    def test_comparable_years_and_missing_fields(self):
        data = self.report()
        self.assertEqual(data["current"]["netDebt"], -5)
        self.assertIsNone(data["current"]["fcf"])
        self.assertEqual(data["previous"]["fcf"], 3)
        self.assertEqual(data["current"]["revenue"], 50)
        self.assertEqual(data["previous"]["profit"], -2)
        self.income.columns = pd.to_datetime(["2022-12-31", "2020-12-31"])
        data = self.report()
        self.assertTrue(data["stale"])
        self.assertIsNone(data["current"]["netDebt"])
        self.assertIsNone(data["previous"])

    def test_sector_exceptions(self):
        bank = self.report("XLF")["current"]
        self.assertEqual(bank["equity"], 9)
        self.assertNotIn("netDebt", bank)
        self.assertNotIn("fcf", bank)
        self.assertNotIn("fcf", self.report("XLRE")["current"])
        self.income = pd.DataFrame()
        self.assertIsNone(self.report())


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.db = self.enterContext(closing(sqlite3.connect(":memory:")))
        alerts.init(self.db)
        push.init(self.db)
        push.subscribe(self.db, "device", "key", "auth")
        self.assets = {}
        for i, symbol in enumerate(("NEE", "EOG", "XOM", "AMZN", "XLC", "XLK")):
            asset = {
                "symbol": symbol,
                "name": symbol,
                "currency": "USD",
                "groups": ["Sector ETFs" if i >= 4 else "Sector Universe"],
            }
            self.assets[symbol] = asset
            event = {
                "kind": "confirmed" if i in (3, 4) else "zone",
                "volume": 100,
                "ratio": 1.1 if i % 2 else 0.9,
                "pattern": "Hammer",
                "close": 10,
                "day": "2026-12-17",
            }
            with patch.object(alerts, "enabled", return_value=True):
                alerts.record(self.db, asset, {"day": event["day"]}, [event])

    @patch.object(push, "webpush")
    def test_push_is_grouped_without_etfs_or_duplicates(self, send):
        push.deliver(self.db, Path("."), self.assets)
        preferences.save(self.db, "push_etf", True)
        push.deliver(self.db, Path("."), self.assets)
        send.assert_called_once()
        data = json.loads(send.call_args.kwargs["data"])
        self.assertEqual(data["url"], "/#alarme")
        self.assertEqual(data["title"], "4 neue Signale")
        self.assertTrue(data["body"].startswith("Bestätigt (1) · AMZN"))
        self.assertIn("2/4", data["body"])
        self.assertNotIn("XLC", data["body"])
        self.assertEqual(len(alerts.history(self.db, self.assets)), 6)

    @patch.object(push, "webpush")
    def test_only_opted_in_device_gets_extra_confirmation(self, send):
        push.subscribe(self.db, "second", "p", "a")
        self.db.execute(
            "INSERT INTO push_priority VALUES(?,?)",
            ("device", json.dumps(["AMZN", "NEE"])),
        )
        preferences.initialize(self.db)
        self.assertEqual(preferences.favorites(self.db), ["AMZN", "NEE"])
        push.deliver(self.db, Path("."), self.assets)
        self.assertEqual(send.call_count, 3)
        for endpoint, count in [("device", 2), ("second", 1)]:
            payloads = [
                c.kwargs["data"]
                for c in send.call_args_list
                if c.kwargs["subscription_info"]["endpoint"] == endpoint
            ]
            self.assertEqual(len(payloads), count)
            self.assertEqual(sum("AMZN" in p for p in payloads), 1)
            self.assertEqual(sum("NEE" in p for p in payloads), 1)

    @patch.object(alerts, "enabled", return_value=True)
    @patch.object(alerts, "send", side_effect=[False, True])
    def test_telegram_retry_and_etf_option(self, send, enabled):
        preferences.save(self.db, "telegram_etf", True)
        for _ in range(3):
            alerts.deliver(self.db, self.assets)
        self.assertEqual(send.call_count, 2)
        self.assertIn("6 Signale", send.call_args.args[0])
        self.assertIn("XLC", send.call_args.args[0])
        self.assertTrue(
            all(e["status"] == "sent" for e in alerts.history(self.db, self.assets))
        )

    def test_explicit_review_survives_reload(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace

        from dashboard.app import Review, app, review_signal

        directory = self.enterContext(TemporaryDirectory())
        path = Path(directory) / "test.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            self.db.backup(db)
        scanner = SimpleNamespace(assets=self.assets, path=path)
        with patch.object(app.state, "scanner", scanner, create=True):
            review_signal(
                Review(symbol="AMZN", day="2026-12-17", kind="confirmed", state="watch")
            )
        with closing(sqlite3.connect(path)) as db:
            states = {s["symbol"]: s["state"] for s in alerts.history(db, self.assets)}
        self.assertEqual(states["AMZN"], "watch")
        self.assertEqual(states["XOM"], "new")
