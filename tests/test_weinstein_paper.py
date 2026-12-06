import datetime as dt

import numpy as np
import pandas as pd
import pytest

from src import weinstein_paper as wp
from tests.test_weinstein_backtest import weekly


def test_find_signals_reports_last_bar_breakout_with_volume():
    sigs = wp.find_signals({"AAA": weekly(n=80), "FLAT": weekly(n=80, spike_last=False)})
    assert [s.symbol for s in sigs] == ["AAA"]
    s = sigs[0]
    assert s.volume_x == pytest.approx(3.0) and s.stop < s.close and s.breakout < s.close


def test_find_signals_skips_short_history():
    assert wp.find_signals({"NEW": weekly(n=20)}) == []


def frame(n=40, stop_break_at=None, sma_break_at=None):
    idx = pd.date_range("2020-01-03", periods=n, freq="W-FRI")
    c = np.full(n, 100.0)
    if sma_break_at is not None:
        c[sma_break_at:] = 50.0
    df = pd.DataFrame({"Open": c.copy(), "High": c + 1, "Low": c - 1, "Close": c, "Volume": 1.0}, index=idx)
    if stop_break_at is not None:
        df.iloc[stop_break_at, df.columns.get_loc("Low")] = 80.0
    return df


def test_follow_waits_until_next_week_exists():
    df = frame(n=33)
    assert wp.follow(df, str(df.index[-1].date()), 90.0).status == "wartet"


def test_follow_stop_hit_is_minus_one_r_without_costs():
    df = frame(stop_break_at=34)
    f = wp.follow(df, str(df.index[32].date()), 90.0, cost=0.0)
    assert f.status == "geschlossen" and f.r == pytest.approx(-1.0)


def test_follow_exit_below_sma_and_open_position():
    df = frame(sma_break_at=36)
    closed = wp.follow(df, str(df.index[32].date()), 90.0, cost=0.0)
    assert closed.status == "geschlossen" and closed.exit == 50.0 and closed.r == pytest.approx(-5.0)
    still = wp.follow(frame(), str(frame().index[32].date()), 90.0, cost=0.0)
    assert still.status == "offen" and still.r == pytest.approx(0.0)


def test_follow_no_entry_when_open_gaps_below_stop():
    df = frame()
    df.iloc[33, df.columns.get_loc("Open")] = 85.0
    assert wp.follow(df, str(df.index[32].date()), 90.0).status == "kein Einstieg"


def test_journal_rows_and_message():
    s = wp.find_signals({"AAA": weekly(n=80)})
    rows = wp.journal_rows(s)
    assert rows[0].zone == "26W-Ausbruch" and rows[0].stop == s[0].stop
    msg = wp.format_message(s, [], dt.date(2026, 12, 5))
    assert "AAA" in msg and "Zu früh" in msg
    assert "Keine neuen Signale" in wp.format_message([], [], dt.date(2026, 12, 5))
