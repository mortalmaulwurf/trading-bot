import datetime as dt

import numpy as np
import pandas as pd

from src import weekly_scan as ws

TODAY = dt.date(2026, 11, 29)  # Sunday


def daily(prices, end=dt.date(2026, 11, 27)):
    idx = pd.bdate_range(end=pd.Timestamp(end), periods=len(prices))
    p = np.asarray(prices, float)
    return pd.DataFrame({"Open": p, "High": p * 1.01, "Low": p * 0.99, "Close": p, "Volume": 1e6}, index=idx)


def weekly_from(prices):
    return md_weekly(daily(prices))


def md_weekly(d):
    return ws.completed_weekly(d, TODAY)


N = 5 * 80
UP = 100 * 1.002 ** np.arange(N)
DOWN = 100 * 0.998 ** np.arange(N)


def test_uptrend_is_stage_2_downtrend_is_stage_4():
    assert ws.classify_stage(weekly_from(UP))[0] == 2
    assert ws.classify_stage(weekly_from(DOWN))[0] == 4


def test_pullback_in_uptrend_is_stage_3_and_base_after_decline_is_stage_1():
    pull = np.concatenate([UP[:-15], UP[-16] * np.linspace(1, 0.8, 15)])
    assert ws.classify_stage(weekly_from(pull))[0] == 3
    base = np.concatenate([DOWN[: N - 140], np.full(140, DOWN[N - 141])])
    assert ws.classify_stage(weekly_from(base))[0] == 1


def test_running_week_is_dropped():
    d = daily(UP, end=dt.date(2026, 11, 25))  # Wednesday
    w = ws.completed_weekly(d, dt.date(2026, 11, 25))
    assert w.index[-1] <= pd.Timestamp(2026, 11, 25)


def test_relative_strength_sign():
    strong, bench = weekly_from(UP), weekly_from(100 * 1.001 ** np.arange(N))
    assert ws.mansfield_rs(strong, bench) > 0
    assert ws.mansfield_rs(bench, strong) < 0


def test_scan_ranks_candidates_first_and_skips_short_history():
    data = {"SPY": daily(100 * 1.001 ** np.arange(N)), "AAA": daily(UP), "BBB": daily(DOWN), "NEW": daily(UP[:50])}
    rows = ws.scan(data, {"AAA": "Alpha"}, TODAY)
    assert [r.symbol for r in rows if r.candidate] == ["AAA"]
    assert "NEW" not in [r.symbol for r in rows] and rows[0].symbol == "AAA"
    msg = ws.format_message(rows, [], TODAY)
    assert "Alpha" in msg and "Phase 2" in msg


def test_benchmark_choice():
    assert ws.benchmark_for("SIE.DE") == "EXS1.DE" and ws.benchmark_for("AAPL") == "SPY"
