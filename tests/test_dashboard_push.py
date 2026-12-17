import json
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pywebpush import WebPushException

from dashboard import push


def database() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE alerts(symbol TEXT, day TEXT, kind TEXT, text TEXT, status TEXT,
                            PRIMARY KEY(symbol, day, kind));
    """)
    push.init(db)
    return db


class PushStoreTest(unittest.TestCase):
    def test_subscription_is_stored_once_and_limited(self):
        db = database()
        for i in range(push.MAX_SUBSCRIPTIONS):
            self.assertTrue(push.subscribe(db, f"https://push.example/{i}", "p", "a"))
        self.assertFalse(push.subscribe(db, "https://push.example/extra", "p", "a"))
        self.assertTrue(push.subscribe(db, "https://push.example/0", "p2", "a2"))
        count = db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0]
        self.assertEqual(count, push.MAX_SUBSCRIPTIONS)

    def test_unsubscribe_removes_device(self):
        db = database()
        push.subscribe(db, "https://push.example/1", "p", "a")
        push.unsubscribe(db, "https://push.example/1")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0], 0)


class VapidKeyTest(unittest.TestCase):
    def test_key_is_created_private_and_stable(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            first = push.public_key(data)
            second = push.public_key(data)
            key_file = data / "vapid_private.pem"
            self.assertEqual(first, second)
            self.assertEqual(len(first), 87)  # 65 Byte unkomprimierter Punkt, Base64url ohne Auffüllung
            self.assertEqual(stat.S_IMODE(os.stat(key_file).st_mode), 0o600)


class DeliverTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.data = Path(self.directory.name)
        self.db = database()
        self.db.execute(
            "INSERT INTO alerts VALUES('AAPL','2026-12-16','zone','AAPL · Apple · Zone erreicht\nText',"
            "'local')"
        )
        self.db.execute(
            "INSERT INTO alerts VALUES('SAP.DE','2026-12-15','zone','SAP · x\nText','history')"
        )
        push.subscribe(self.db, "https://push.example/device", "p256", "auth")
        self.db.commit()

    def tearDown(self):
        self.directory.cleanup()

    def test_new_alert_is_sent_once_with_chart_link(self):
        with mock.patch.object(push, "webpush") as send:
            self.assertEqual(push.deliver(self.db, self.data, {"AAPL": {}, "SAP.DE": {}}), 1)
            self.assertEqual(push.deliver(self.db, self.data, {"AAPL": {}, "SAP.DE": {}}), 0)
        self.assertEqual(send.call_count, 1)
        payload = json.loads(send.call_args.kwargs["data"])
        self.assertEqual(payload["url"], "/?symbol=AAPL")
        self.assertEqual(payload["title"], "AAPL · Apple · Zone erreicht")

    def test_gone_device_is_removed(self):
        response = mock.Mock(status_code=410)
        with mock.patch.object(push, "webpush", side_effect=WebPushException("gone", response=response)):
            push.deliver(self.db, self.data, {"AAPL": {}})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0], 0)

    def test_network_error_does_not_raise(self):
        with mock.patch.object(push, "webpush", side_effect=OSError("offline")):
            self.assertEqual(push.deliver(self.db, self.data, {"AAPL": {}}), 0)

    def test_alerts_without_devices_are_marked_done(self):
        self.db.execute("DELETE FROM push_subscriptions")
        with mock.patch.object(push, "webpush") as send:
            push.deliver(self.db, self.data, {"AAPL": {}})
        send.assert_not_called()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM push_sent").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
