import numpy as np
import pandas as pd

from src import f3_scan as f
from src.evening import f3_journal_rows


def bars(prices):
    idx = pd.bdate_range(end="2026-12-01", periods=len(prices))
    p = np.asarray(prices, float)
    return pd.DataFrame({"Open": p, "High": p * 1.005, "Low": p * 0.995, "Close": p, "Volume": 1e6}, index=idx)


def base(n=300):
    return list(np.linspace(80, 100, n - 40)) + [100.0] * 40  # rise, then a flat month (no breakout)


def test_fresh_breakout_is_new_entry_with_stop_and_size():
    s = f.evaluate("X", "Xx", bars(base() + [103.0]))
    assert s is not None and s.status == "neu"
    assert s.stop < s.close and s.breakout < s.close
    assert s.shares >= 0 and s.real_risk <= f.RISK_EUR


def test_model_position_stays_open_then_exits():
    up = base() + [103.0] + list(np.linspace(104, 120, 30))
    s = f.evaluate("X", "Xx", bars(up))
    assert s.status == "offen" and s.entry is not None and s.r_now > 0
    down = up + [108.0]  # below the low of the previous 20 days, above the stop
    s2 = f.evaluate("X", "Xx", bars(down))
    assert s2.status == "ausstieg"


def test_quiet_market_gives_nothing():
    assert f.evaluate("X", "Xx", bars(base())) is None


def test_message_and_journal_rows():
    s = f.evaluate("X", "Xx", bars(base() + [103.0]))
    text = "\n".join(f.format_section([s], {"X": "Zahlen morgen (03.12.)"}))
    assert "Kauf zur Eröffnung" in text and "⚠️ Zahlen morgen" in text
    (row,) = f3_journal_rows([s])
    assert row.zone == "20T-Ausbruch" and row.stop == s.stop and row.target == s.exit_level
