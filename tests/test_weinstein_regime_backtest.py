import numpy as np
import pandas as pd

from src import backtest as bt
from src import weinstein_regime_backtest as wr
from tests.test_weinstein_backtest import weekly


def trade_frame():
    """Rising stock with one volume breakout at bar 70 and a crash from bar 90 (one closed trade)."""
    df = weekly(n=120, spike_last=False)
    df.iloc[70, df.columns.get_loc("Volume")] = 300.0
    df.iloc[90:, df.columns.get_indexer(["Open", "High", "Low", "Close"])] = 50.0
    return df


def test_market_regime_true_in_uptrend_false_early_and_in_downtrend():
    up = wr.market_regime(weekly(n=80, spike_last=False))
    assert bool(up.iloc[-1]) and not up.iloc[:33].any()
    down = weekly(n=80, spike_last=False)
    for col in ("Open", "High", "Low", "Close"):
        down[col] = 300 - down[col]
    assert not wr.market_regime(down).iloc[-1]


def test_regime_uses_no_future_data():
    spy = weekly(n=80, spike_last=False)
    before = wr.market_regime(spy).iloc[:50]
    wrecked = spy.copy()
    wrecked.iloc[50:, wrecked.columns.get_indexer(["Open", "High", "Low", "Close"])] = 1.0
    assert wr.market_regime(wrecked).iloc[:50].equals(before)


def test_filter_and_blocked_entries_split_the_base_entries():
    df = weekly(n=80)
    base = wr.weinstein(df)
    assert base.entry.iloc[-1]
    mixed = pd.Series(np.arange(len(df)) % 2 == 0, index=df.index)
    kept, blocked = wr.weinstein_with_regime(mixed)(df).entry, wr.weinstein_blocked_by_regime(mixed)(df).entry
    assert not (kept & blocked).any() and (kept | blocked).equals(base.entry)
    on, off = pd.Series(True, index=df.index), pd.Series(False, index=df.index)
    assert wr.weinstein_with_regime(on)(df).entry.equals(base.entry)
    assert not wr.weinstein_with_regime(off)(df).entry.any()


def test_regime_is_forward_filled_onto_a_stock_with_missing_weeks():
    df = weekly(n=80)
    regime = pd.Series([i % 2 == 0 for i in range(40)], index=df.index[::2])    # known for every second week only
    aligned = wr._aligned(regime, df.index)
    assert aligned.iloc[1] == regime.iloc[0] and aligned.iloc[3] == regime.iloc[1] and aligned.iloc[5] == regime.iloc[2]


def test_run_universe_regime_on_equals_plain_and_off_removes_the_trade():
    data = {"A": trade_frame()}
    idx = data["A"].index
    plain = bt.run_universe(data, wr.weinstein)
    assert len(plain) == 1 and plain[0].r < 0
    assert bt.run_universe(data, wr.weinstein_with_regime(pd.Series(True, index=idx))) == plain
    assert bt.run_universe(data, wr.weinstein_with_regime(pd.Series(False, index=idx))) == []
    assert bt.run_universe(data, wr.weinstein_blocked_by_regime(pd.Series(False, index=idx))) == plain


def test_decide_thresholds_are_stricter_than_plain_weinstein():
    s = lambda n, r: bt.Stats(n, r, 1.5, 0.5, r)
    assert wr.decide(s(450, 0.30), 0.05) == "Marktfilter trägt"
    assert wr.decide(s(350, 0.30), 0.05) == "Marktfilter trägt nicht"
    assert wr.decide(s(450, 0.27), 0.05) == "Marktfilter trägt nicht"     # +0.25 would pass plain Weinstein
    assert wr.decide(s(450, 0.30), -0.01) == "Marktfilter trägt nicht"
