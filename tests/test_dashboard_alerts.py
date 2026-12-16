import json
import logging
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.dashboard.alerts import find_events, format_message, run_alerts
from src.dashboard.universe import AlertSettings


def _asset(status: int, trend_ok: bool = True, vol: float = 2.0, symbol: str = "AAA") -> dict:
    zone = {"top": 102.0, "bottom": 100.0, "val": 101.0, "poc": 105.0, "vah": 108.0, "target": 105.0}
    plan = {"entry": 103.0, "stop": 99.0, "target": 105.0, "crv": 2.5, "max_entry": 103.5, "qty": 3, "net_crv": 2.0, "ok": True}
    res = {"status": status, "trend_ok": trend_ok, "vol_ratio": vol, "last_close": 101.0, "zone": zone, "plan": plan if status == 3 else None}
    return {"symbol": symbol, "name": "A_B*", "tf": {"1d": res}}


SETTINGS = AlertSettings(timeframes=("1d",))


class FindEventsTest(unittest.TestCase):
    def test_entering_zone_fires_once(self):
        events, state = find_events([_asset(1)], {"AAA|1d": 0}, SETTINGS)
        self.assertEqual([e["kind"] for e in events], ["in_zone"])
        again, _ = find_events([_asset(1)], state, SETTINGS)
        self.assertEqual(again, [])

    def test_confirmation_fires_from_pending(self):
        events, _ = find_events([_asset(3)], {"AAA|1d": 2}, SETTINGS)
        self.assertEqual([e["kind"] for e in events], ["confirmed"])

    def test_in_zone_needs_trend_but_confirmation_does_not(self):
        self.assertEqual(find_events([_asset(1, trend_ok=False)], {}, SETTINGS)[0], [])
        self.assertEqual(len(find_events([_asset(3, trend_ok=False)], {}, SETTINGS)[0]), 1)

    def test_min_volume_filter(self):
        strict = AlertSettings(timeframes=("1d",), min_vol_ratio=1.5)
        self.assertEqual(find_events([_asset(1, vol=1.0)], {}, strict)[0], [])
        self.assertEqual(len(find_events([_asset(1, vol=1.6)], {}, strict)[0]), 1)

    def test_message_is_markdown_safe_and_has_volume(self):
        events, _ = find_events([_asset(3)], {}, SETTINGS)
        text = format_message(events)
        self.assertNotIn("A_B*", text)
        self.assertIn("2,0x", text.replace(".", ","))
        self.assertIn("Papier", text)


class RunAlertsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "state.json"
        self.addCleanup(self.tmp.cleanup)

    def test_first_run_is_silent_and_stores_state(self):
        send = mock.Mock(return_value=True)
        events = run_alerts([_asset(1)], SETTINGS, self.path, send=send, credentials=("t", "c"))
        self.assertEqual(events, [])
        send.assert_not_called()
        self.assertEqual(json.loads(self.path.read_text()), {"AAA|1d": 1})

    def test_later_transition_is_sent(self):
        self.path.write_text(json.dumps({"AAA|1d": 0}))
        send = mock.Mock(return_value=True)
        events = run_alerts([_asset(1)], SETTINGS, self.path, send=send, credentials=("t", "c"))
        self.assertEqual(len(events), 1)
        send.assert_called_once()

    def test_failed_send_keeps_old_state_for_retry(self):
        self.path.write_text(json.dumps({"AAA|1d": 0}))
        run_alerts([_asset(1)], SETTINGS, self.path, send=mock.Mock(return_value=False), credentials=("t", "c"))
        self.assertEqual(json.loads(self.path.read_text()), {"AAA|1d": 0})

    def test_without_credentials_nothing_is_sent_or_lost(self):
        self.path.write_text(json.dumps({"AAA|1d": 0}))
        send = mock.Mock()
        run_alerts([_asset(1)], SETTINGS, self.path, send=send, credentials=(None, None))
        send.assert_not_called()
        self.assertEqual(json.loads(self.path.read_text()), {"AAA|1d": 0})


class NotifierTokenTest(unittest.TestCase):
    def test_token_is_not_logged_on_failure(self):
        import requests

        from src.notifier import send_telegram_message

        with mock.patch("src.notifier.requests.post", side_effect=requests.ConnectionError("failed for https://api.telegram.org/botSECRET123/sendMessage")):
            with self.assertLogs("src.notifier", level=logging.ERROR) as logs:
                self.assertFalse(send_telegram_message("SECRET123", "1", "x"))
        self.assertNotIn("SECRET123", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
