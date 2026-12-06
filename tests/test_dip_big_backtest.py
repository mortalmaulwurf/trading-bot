import numpy as np
import pandas as pd
import pytest

from src import backtest as bt
from src import dip_backtest as db
from src import dip_big_backtest as dbb
from tests.test_dip_backtest import flat, one_signal  # noqa: F401  (fixture re-used)


def frame_with_event(pos=300, n=700):
    df = flat(n)
    df.iloc[pos, df.columns.get_loc("Open")] = 110.0       # +10 % gap
    df.iloc[pos, df.columns.get_loc("Volume")] = 5e6        # 5x volume
    return df


def test_events_need_gap_and_volume():
    df = frame_with_event()
    ev = dbb.events(df)
    assert list(ev) == [df.index[300]]
    df2 = frame_with_event()
    df2.iloc[300, df2.columns.get_loc("Volume")] = 1e6
    assert len(dbb.events(df2)) == 0


def test_block_marks_window_before_expected_reports_only_after_the_event():
    df = frame_with_event()
    block = dbb.earnings_block(df, dbb.events(df))
    day0 = df.index[300]
    assert not block[:300].any()
    expected = day0 + pd.Timedelta(days=91)
    j = df.index.get_indexer([expected], method="nearest")[0]
    assert block[j] and block[j - 3]
    assert not block[j + 20] or (df.index[j + 20] - day0).days >= 91 * 2 - 7


def test_entry_block_prevents_the_trade(one_signal):  # noqa: F811
    df = flat()
    df.iloc[db.MIN_HISTORY + 3, df.columns.get_loc("Low")] = 94
    assert len(db.simulate_dip("X", df, flat(), cost=0.0)) == 1
    block = np.ones(len(df), dtype=bool)
    assert db.simulate_dip("X", df, flat(), cost=0.0, entry_block=block) == []


def test_signal_cache_is_filled_and_reused(one_signal):  # noqa: F811
    df = flat()
    cache: dict = {}
    first = db.simulate_dip("X", df, flat(), cost=0.0, signal_cache=cache)
    assert cache and len(cache) >= 1
    second = db.simulate_dip("X", df, flat(), cost=0.0, signal_cache=cache)
    assert first == second


def test_pack_roundtrip_and_decide():
    t = bt.Trade("A", pd.Timestamp("2022-01-03"), pd.Timestamp("2022-01-10"), 100.0, 105.0, 95.0, 1.0)
    assert dbb._unpack(dbb._pack([t])) == [t]
    s = bt.Stats(600, 0.30, 1.5, 0.4, 0.3)
    assert dbb.decide(s, 0.05) == "trägt"
    assert dbb.decide(s, 0.05, gain=0.02) == "trägt nicht"
    assert dbb.decide(bt.Stats(400, 0.30, 1.5, 0.4, 0.3), 0.05) == "trägt nicht"
