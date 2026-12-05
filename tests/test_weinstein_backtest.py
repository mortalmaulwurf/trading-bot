import numpy as np
import pandas as pd

from src import backtest as bt
from src import weinstein_backtest as wb


def weekly(n=60, spike_last=True):
    idx = pd.date_range("2020-01-03", periods=n, freq="W-FRI")
    c = 100 + 0.5 * np.arange(n)
    vol = np.full(n, 100.0)
    if spike_last:
        vol[-1] = 300.0
    return pd.DataFrame({"Open": c, "High": c + 0.1, "Low": c - 0.1, "Close": c, "Volume": vol}, index=idx)


def test_entry_needs_volume_spike_in_main_variant():
    assert wb.weinstein(weekly()).entry.iloc[-1]
    assert not wb.weinstein(weekly(spike_last=False)).entry.any()
    assert wb.without_volume(weekly(spike_last=False)).entry.iloc[-1]


def test_no_entry_before_enough_history():
    assert not wb.without_volume(weekly()).entry.iloc[:30].any()


def test_stop_is_ten_week_low_and_exit_below_sma():
    df = weekly()
    sig = wb.weinstein(df)
    assert sig.stop.iloc[-1] == df["Low"].iloc[-10:].min()
    falling = df.copy()
    falling.iloc[-1, falling.columns.get_loc("Close")] = 10.0
    assert wb.weinstein(falling).exit_close.iloc[-1]


def test_decide_thresholds():
    s = lambda n, r: bt.Stats(n, r, 1.5, 0.5, r)
    assert wb.decide(s(600, 0.30), 0.05) == "Weinstein trägt"
    assert wb.decide(s(400, 0.30), 0.05) == "Weinstein trägt nicht"
    assert wb.decide(s(600, 0.20), 0.05) == "Weinstein trägt nicht"
    assert wb.decide(s(600, 0.30), -0.01) == "Weinstein trägt nicht"
