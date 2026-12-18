import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from dashboard import journal, preferences, push


class SharedBookTests(unittest.TestCase):
    def setUp(self):
        self.trade = {
            "symbol": "SAP.DE",
            "day": "2026-03-20",
            "entry": 3.12,
            "qty": 15,
            "exit": None,
            "cost": 2,
            "note": "A",
        }
        path = Path(self.enterContext(TemporaryDirectory())) / "dashboard.sqlite3"
        self.phone = sqlite3.connect(path)
        self.tablet = sqlite3.connect(path)
        self.addCleanup(self.phone.close)
        self.addCleanup(self.tablet.close)
        push.init(self.phone)
        preferences.initialize(self.phone)
        journal.initialize(self.phone)

    def test_device_merge_preserves_explicit_removals(self):
        preferences.update_favorites(self.phone, ["SPY", "AAPL"], "migrate")
        preferences.update_favorites(self.tablet, ["AAPL"], "remove")
        preferences.update_favorites(self.tablet, ["XLK"], "add")
        preferences.update_favorites(self.phone, ["AAPL", "SAP.DE"], "migrate")
        preferences.initialize(self.tablet)
        self.assertEqual(preferences.favorites(self.tablet), ["SAP.DE", "SPY", "XLK"])
        preferences.update_favorites(self.phone, ["AAPL"], "add")
        self.assertIn("AAPL", preferences.favorites(self.tablet))

    def test_stale_edit_cannot_overwrite_sale(self):
        journal.write(
            self.phone, journal.Change(action="save", revision=0, trades=[self.trade])
        )
        sale = self.trade | {"exit": 0, "sold": "2026-03-21"}
        journal.write(
            self.tablet, journal.Change(action="save", revision=1, trades=[sale])
        )
        self.assertIsNone(
            journal.write(
                self.phone, journal.Change(action="save", revision=1, trades=[])
            )
        )
        journal.initialize(self.phone)
        self.assertEqual(journal.read(self.phone), {"revision": 2, "trades": [sale]})

    def test_legacy_import_keeps_multiplicity_and_does_not_restore_deletions(self):
        old = [self.trade, self.trade]
        journal.write(
            self.phone, journal.Change(action="migrate", revision=0, trades=old)
        )
        journal.write(
            self.tablet, journal.Change(action="migrate", revision=1, trades=old)
        )
        self.assertEqual(journal.read(self.phone)["trades"], old)
        journal.write(self.tablet, journal.Change(action="save", revision=1, trades=[]))
        other = self.trade | {"symbol": "MSFT"}
        journal.write(
            self.phone,
            journal.Change(action="migrate", revision=2, trades=old + [other]),
        )
        self.assertEqual(journal.read(self.tablet)["trades"], [other])
        journal.write(
            self.phone, journal.Change(action="import", revision=3, trades=old)
        )
        self.assertEqual(journal.read(self.tablet)["trades"], old + [other])

    def test_invalid_sales_are_rejected(self):
        for fields in (
            {"sold": "2026-03-21"},
            {"sold": "2026-03-01", "exit": 1},
            {"entry": float("inf")},
            {"qty": 0},
        ):
            with self.assertRaises(ValidationError):
                journal.Trade(**(self.trade | fields))
