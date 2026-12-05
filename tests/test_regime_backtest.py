import numpy as np
import pandas as pd

from src import backtest as bt
from src import regime_backtest as rb


def frame(n=260, start=100.0, step=0.5):
    idx = pd.bdate_range("2020-01-01", periods=n)
    c = start + step * np.arange(n)
    return pd.DataFrame({"Open": c, "High": c + 0.1, "Low": c - 0.1, "Close": c, "Volume": 1.0}, index=idx)


def test_regime_true_in_uptrend_false_in_downtrend():
    up = rb.regime_series(frame())
    assert bool(up.iloc[-1]) and not bool(up.iloc[10])
    down = rb.regime_series(frame(step=-0.1))
    assert not down.iloc[-1]


def test_filter_blocks_entries_when_regime_off():
    df = frame()
    base = bt.f3(df)
    assert base.entry.any()
    off = pd.Series(False, index=df.index)
    assert not rb.f3_with_regime(off)(df).entry.any()
    on = pd.Series(True, index=df.index)
    assert rb.f3_with_regime(on)(df).entry.equals(base.entry)


def test_decide_thresholds():
    s = lambda n, r: bt.Stats(n, r, 1.5, 0.5, r)
    assert rb.decide(s(2500, 0.30), 0.05) == "Filter trägt"
    assert rb.decide(s(1500, 0.30), 0.05) == "Filter trägt nicht"
    assert rb.decide(s(2500, 0.20), 0.05) == "Filter trägt nicht"
    assert rb.decide(s(2500, 0.30), -0.01) == "Filter trägt nicht"
