import datetime as dt

from src import dip_scan as d
from src import earnings as e

TODAY = dt.date(2026, 12, 2)


def test_lookup_is_cached_per_day_and_errors_become_unknown(tmp_path):
    calls = []

    def fetch(sym):
        calls.append(sym)
        if sym == "BAD":
            raise RuntimeError("down")
        return dt.date(2026, 12, 5)

    path = tmp_path / "e.json"
    assert e.next_earnings(["AAA", "BAD"], TODAY, path, fetch) == {"AAA": dt.date(2026, 12, 5), "BAD": None}
    e.next_earnings(["AAA", "BAD"], TODAY, path, fetch)
    assert calls == ["AAA", "BAD"]  # second call served from cache
    e.next_earnings(["AAA"], TODAY + dt.timedelta(days=1), path, fetch)
    assert calls[-1] == "AAA"


def test_past_dates_are_dropped(tmp_path):
    out = e.next_earnings(["AAA"], TODAY, tmp_path / "e.json", lambda s: dt.date(2026, 11, 1))
    assert out == {"AAA": None}


def test_warning_window():
    assert e.warning(TODAY, TODAY) == "Zahlen heute (02.12.)"
    assert e.warning(TODAY + dt.timedelta(days=3), TODAY) == "Zahlen in 3 Tagen (05.12.)"
    assert e.warning(TODAY + dt.timedelta(days=30), TODAY) is None
    assert e.warning(None, TODAY) is None


def test_first_date_handles_lists_and_datetimes():
    assert e._first_date([dt.datetime(2026, 12, 9, 22), dt.date(2026, 12, 8)]) == dt.date(2026, 12, 8)
    assert e._first_date([]) is None


def test_message_shows_earnings_warning():
    c = d.DipCandidate("2026-12-02", "AAA", "Aaa", 100, 110, 9.1, "Jahr POC", 99.5, -0.5, 95, "Jahr VAH", 115, 3.0)
    msg = d.format_message(d.DipResult([c], {"a": 1}), [], TODAY, {"AAA": "Zahlen in 3 Tagen (05.12.)"})
    assert "⚠️ Zahlen in 3 Tagen (05.12.)" in msg
