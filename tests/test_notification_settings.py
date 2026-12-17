import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import alerts, preferences, push


class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        alerts.init(self.db)
        push.init(self.db)

    def test_existing_phone_prefers_push_once(self):
        push.subscribe(self.db, "https://example.org", "p", "a")
        preferences.initialize(self.db)
        values = preferences.read(self.db)
        self.assertFalse(values["telegram_zone"])
        self.assertFalse(values["telegram_confirmed"])
        self.assertTrue(values["push_confirmed"])
        preferences.save(self.db, "telegram_zone", True)
        preferences.initialize(self.db)
        self.assertTrue(preferences.read(self.db)["telegram_zone"])

    @patch.object(alerts, "enabled", return_value=True)
    @patch.object(alerts, "send", return_value=True)
    @patch.object(push, "webpush")
    def test_split_channels_and_no_replay(self, mobile, telegram, enabled):
        db = self.db
        preferences.initialize(db)
        self.assertTrue(preferences.read(db)["telegram_zone"])
        push.subscribe(db, "https://example.org", "p", "a")
        preferences.save(db, "push_zone", False)
        preferences.save(db, "telegram_confirmed", False)
        asset = {"symbol": "ABC", "name": "Example", "currency": "EUR"}
        events = [
            {
                "day": "2026-12-17",
                "volume": 100,
                "ratio": 1,
                "close": 10,
                "pattern": "Hammer",
                "kind": k,
            }
            for k in ("zone", "confirmed")
        ]
        alerts.record(db, asset, {"day": "2026-12-17"}, events)
        for _ in range(2):
            push.deliver(db, Path("."), {"ABC"})
            alerts.deliver(db, {"ABC"})
            preferences.save(db, "push_zone", True)
            preferences.save(db, "telegram_confirmed", True)
        telegram.assert_called_once()
        mobile.assert_called_once()
        self.assertIn("Zone erreicht", telegram.call_args.args[0])
        self.assertIn("confirmed", mobile.call_args.kwargs["data"])
        self.assertEqual(len(alerts.history(db, {"ABC"})), 2)
