import numpy as np
import pandas as pd

from src import backtest as bt


def frame(open_, high, low, close, start="2020-01-01"):
    idx = pd.bdate_range(start=start, periods=len(close))
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": 1e6}, index=idx)


def scripted(entry_at, stop, exit_at=()):
    def strat(df):
        e = pd.Series(False, index=df.index); e.iloc[list(entry_at)] = True
        x = pd.Series(False, index=df.index); x.iloc[list(exit_at)] = True
        return bt.Signals(e, pd.Series(stop, index=df.index, dtype=float), x)
    return strat


def flat_df(n=10, price=100.0):
    p = np.full(n, price)
    return frame(p, p + 1, p - 1, p)


def test_exit_signal_gives_expected_r_and_costs():
    n = 10
    o = np.array([100, 100, 100, 110, 110, 110, 120, 120, 120, 120.0])
    df = frame(o, o + 1, o - 1, o)
    trades = bt.simulate("X", df, scripted([1], 95.0, [4]), cost=0.0)
    t = trades[0]
    assert t.entry == 100 and t.exit == 110 and t.r == 2.0  # (110-100)/(100-95)
    with_cost = bt.simulate("X", df, scripted([1], 95.0, [4]), cost=0.001)[0]
    assert with_cost.r < t.r


def test_stop_hit_and_gap_through_stop():
    o = np.array([100, 100, 100, 100, 100, 100.0])
    df = frame(o, o + 1, o - 1, o)
    df.iloc[3, df.columns.get_loc("Low")] = 90.0
    t = bt.simulate("X", df, scripted([1], 95.0), cost=0.0)[0]
    assert t.exit == 95.0 and t.r == -1.0
    gap = frame(o, o + 1, o - 1, o)
    gap.iloc[3, gap.columns.get_loc("Open")] = 80.0
    g = bt.simulate("X", gap, scripted([1], 95.0), cost=0.0)[0]
    assert g.exit == 80.0 and g.r < -1.0


def test_open_position_is_not_counted_and_no_overlap():
    df = flat_df()
    assert bt.simulate("X", df, scripted([1, 2, 3], 95.0), cost=0.0) == []


def test_f3_enters_on_breakout_above_sma200_only():
    up = 100 * 1.003 ** np.arange(260)
    brk = up.copy(); brk[-1] *= 1.05
    df = frame(brk, brk * 1.005, brk * 0.995, brk)
    s = bt.f3(df)
    assert bool(s.entry.iloc[-1])
    down = 300 * 0.997 ** np.arange(260); down[-1] *= 1.15
    d2 = frame(down, down * 1.005, down * 0.995, down)
    assert not bool(bt.f3(d2).entry.iloc[-1])  # below SMA200


def make_trades(rs, start="2018-01-01", step=20):
    dates = pd.bdate_range(start=start, periods=len(rs) * step)[::step]
    return [bt.Trade("X", d, d, 100, 100, 95, r) for d, r in zip(dates, rs)]


def test_stats_and_best_trade_removal():
    s = bt.stats(make_trades([2, -1, -1, 5]))
    assert s.n == 4 and s.avg_r == 1.25 and s.avg_r_without_best == 0.0 and s.profit_factor == 3.5


def test_evaluate_passes_a_robust_strategy_and_fails_too_few_trades():
    rs = ([1.0, -0.5, 0.8, -0.4] * 20)
    good = make_trades(rs, step=30)
    weak = make_trades([0.1, -0.1] * 20, step=30)
    v = bt.evaluate(good, good, [good], weak)
    assert v.passed, v.checks
    few = make_trades([1.0, -0.5] * 5)
    assert not bt.evaluate(few, few, [few], weak).checks["min_30_trades"]
    assert "BESTANDEN" in bt.report("Test", v)


def test_evaluate_fails_when_oos_collapses():
    is_t = make_trades([1.0, -0.5] * 20, start="2016-01-01", step=20)    # all before 2022
    oos_t = make_trades([0.05, -0.04] * 20, start="2022-03-01", step=20)  # almost flat
    t = is_t + oos_t
    v = bt.evaluate(t, t, [t], make_trades([0.0, 0.0]))
    assert not v.checks["is_oos_positive_oos_half_of_is"] and not v.passed
    assert all(x.entry_date <= bt.IS_END for x in is_t) and all(x.entry_date > bt.IS_END for x in oos_t)
