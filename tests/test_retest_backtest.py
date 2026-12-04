import numpy as np
import pandas as pd

from src import backtest as bt
from src import retest_backtest as rb


def arrays(o, h, l):
    return np.array(o, float), np.array(h, float), np.array(l, float)


def run(o, h, l, exit_sig=None, s=0, level=100.0, stop=90.0, window=10, cost=0.0):
    o, h, l = arrays(o, h, l)
    ex = np.zeros(len(o), bool) if exit_sig is None else np.array(exit_sig, bool)
    return rb._try_retest(o, h, l, ex, s, level, stop, window, cost)


def test_fill_at_level_then_stop():
    # day1 touches the level 100, day2 stops out at 90: R = (90-100)/(100-90) = -1
    hit, why = run([105, 104, 95, 95], [106, 105, 96, 96], [103, 99, 89, 94])
    assert why == "gefüllt" and hit[2] == 100 and hit[3] == 90 and hit[4] == -1.0


def test_gap_below_limit_fills_at_open():
    hit, _ = run([110, 98, 120, 120], [111, 99, 121, 121], [108, 97, 119, 119], exit_sig=[0, 0, 1, 0])
    assert hit[2] == 98                                  # opened below the limit: filled at the open
    assert hit[3] == 120 and hit[4] == (120 - 98) / (98 - 90)


def test_expires_without_touch():
    hit, why = run([110] * 12, [112] * 12, [108] * 12, window=5)
    assert hit is None and why == "verfallen"


def test_window_counts_from_next_day():
    # touch on the 6th day after the signal is outside a 5-day window, inside a 6-day window
    o, h, l = [110] * 8, [112] * 8, [108] * 8
    l[6] = 99
    assert run(o, h, l, window=5)[1] == "verfallen"
    assert run(o, h, l, window=6)[1] in ("gefüllt", "offen")


def test_cancel_on_gap_below_stop_or_exit_signal_or_level_below_stop():
    assert run([110, 85, 100], [111, 86, 101], [108, 84, 99])[1] == "Stop vor Füllung"
    assert run([110, 110, 100], [111, 111, 101], [108, 108, 99], exit_sig=[0, 1, 0])[1] == "Ausstieg vor Füllung"
    assert run([110, 110], [111, 111], [108, 99], level=85.0, stop=90.0)[1] == "Level unter Stop"


def test_same_day_fill_and_stop_counts_the_stop():
    hit, why = run([110, 105, 95], [111, 106, 96], [108, 88, 94])
    assert why == "gefüllt" and hit[1] == 1 and hit[3] == 90


def test_open_position_is_not_counted():
    assert run([110, 99, 100, 101], [111, 100, 101, 102], [108, 98, 99, 100])[1] == "offen"


def make_df():
    # long rise, flat month, breakout, dip back to the old high, then run up and a final drop
    base = list(np.linspace(60, 100, 360)) + [100.0] * 40
    up = [103.0, 106.0, 101.0, 100.5, 104.0] + list(np.linspace(105, 130, 30)) + [90.0] * 3
    p = np.array(base + up)
    idx = pd.bdate_range(end="2026-12-01", periods=len(p))
    return pd.DataFrame({"Open": p, "High": p * 1.005, "Low": p * 0.995, "Close": p, "Volume": 1e6}, index=idx)


def test_pairs_and_summary_on_synthetic_breakout():
    pairs = rb.retest_pairs("X", make_df(), window=10)
    assert pairs and pairs[0].base.entry > 0
    filled = [p for p in pairs if p.retest]
    assert filled and filled[0].retest.entry < filled[0].base.entry   # buys cheaper than the breakout open
    assert filled[0].retest.stop == filled[0].base.stop
    s = rb.summarize(pairs)
    assert s.signals == len(pairs) and 0 < s.filled <= s.signals
    # unfilled signals count as 0 R in the per-signal figure
    assert abs(s.per_signal_retest - np.mean([p.retest.r if p.retest else 0.0 for p in pairs])) < 1e-12


def test_summary_empty_and_verdict_keys():
    assert rb.summarize([]).signals == 0
    df = make_df()
    by = {w: rb.run_universe({"X": df}, w) for w in rb.WINDOWS}
    ok, checks = rb.verdict(by, rb.run_universe({"X": df}, 10, 0.002))
    assert isinstance(ok, bool) and len(checks) == 5
