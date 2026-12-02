import numpy as np
import pandas as pd
import pytest

from src import dip_backtest as db
from src import dip_scan as d

N = db.MIN_HISTORY + 40


def flat(n=N, price=100.0):
    idx = pd.bdate_range("2020-01-01", periods=n)
    p = np.full(n, price)
    return pd.DataFrame({"Open": p, "High": p + 0.5, "Low": p - 0.5, "Close": p, "Volume": 1e6}, index=idx)


@pytest.fixture
def one_signal(monkeypatch):
    """Trend filter always on; exactly one signal on bar MIN_HISTORY: entry 100, stop 95 (1 R = 5), target 110."""
    monkeypatch.setattr(db, "trend_mask", lambda daily, bench: pd.Series(True, index=daily.index))
    monkeypatch.setattr(db, "below_30w", lambda daily: pd.Series(False, index=daily.index))

    def fake(symbol, name, daily, rules=d.RULES, zones_fn=None):
        if len(daily) == db.MIN_HISTORY + 1:
            return d.DipCandidate("x", symbol, name, 100, 110, 9, "Jahr VAL", 99, -1, 95, "Jahr VAH", 110, 2.0), "ok"
        return None, "dip"

    monkeypatch.setattr(db.dip, "evaluate_symbol", fake)


def run(df, **kw):
    return db.simulate_dip("X", df, flat(), cost=0.0, **kw)


def test_stop_hit_is_minus_one_r(one_signal):
    df = flat()
    df.iloc[db.MIN_HISTORY + 3, df.columns.get_loc("Low")] = 94
    (t,) = run(df)
    assert t.r == pytest.approx(-1.0)


def test_simple_exit_takes_full_target(one_signal):
    df = flat()
    df.iloc[db.MIN_HISTORY + 3, df.columns.get_loc("High")] = 111
    (t,) = run(df, exit_mode="simple")
    assert t.r == pytest.approx(2.0)


def test_plan_exit_half_at_target_rest_trailed(one_signal):
    df = flat()
    k = db.MIN_HISTORY + 3
    df.iloc[k, df.columns.get_loc("High")] = 111            # half out at 110 (+2 R on half)
    df.iloc[k + 1:, df.columns.get_loc("Low")] = 99.5       # trailing stop sits at 99.5 ...
    df.iloc[k + 1:, df.columns.get_loc("Close")] = 100
    df.iloc[k + 5, df.columns.get_loc("Low")] = 98          # ... but never below breakeven 100
    (t,) = run(df)
    assert t.r == pytest.approx(0.5 * 2.0 + 0.5 * 0.0)


def test_breakeven_after_one_r(one_signal):
    df = flat()
    k = db.MIN_HISTORY + 3
    df.iloc[k, df.columns.get_loc("High")] = 105.5          # +1 R reached
    df.iloc[k + 2, df.columns.get_loc("Low")] = 94          # would be -1 R without breakeven
    (t,) = run(df)
    assert t.r == pytest.approx(0.0)


def test_trend_mask_uses_only_completed_weeks():
    idx = pd.bdate_range("2015-01-01", "2020-12-31")
    up = pd.DataFrame({"Close": np.linspace(50, 200, len(idx))}, index=idx)
    for c in ("Open", "High", "Low"):
        up[c] = up["Close"]
    up["Volume"] = 1e6
    bench = up.copy()
    bench["Close"] = bench[["Open", "High", "Low"]] = 100.0
    m = db.trend_mask(up, bench)
    assert m.iloc[-1] and not m.iloc[0]
    # Thursday before a Friday must not see the value of that Friday's week
    fri = m.index[m.index.dayofweek == 4][100]
    thu = fri - pd.Timedelta(days=1)
    weekly = m.resample("W-FRI").last()
    assert m.loc[thu] == weekly.shift(1).loc[fri]


def test_gap_entry_near_stop_is_measured_against_planned_risk(one_signal):
    df = flat()
    k = db.MIN_HISTORY + 1
    df.iloc[k, df.columns.get_loc("Open")] = 95.01           # opens a cent above the stop
    df.iloc[k + 2, df.columns.get_loc("Open")] = 90          # then gaps far below it
    df.iloc[k + 2, df.columns.get_loc("Low")] = 89.5
    (t,) = run(df)
    assert t.r == pytest.approx((90 - 95.01) / 5)            # about -1 R, not -500 R
