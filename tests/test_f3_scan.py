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


def test_shares_use_eur_and_usd_rate_and_skip_when_not_one_share():
    from src import capital_check as cc

    n, risk, value = f._shares("RWE.DE", 60.70, 56.94)           # 15 / 3.76 = 3.99 -> 3 shares, all in EUR
    assert n == 3 and abs(risk - 11.28) < 0.01 and abs(value - 182.1) < 0.01
    n, risk, value = f._shares("MSFT", 400.0, 380.0)             # 20 USD = 17.24 EUR per share > 15 EUR
    assert n == 0 and risk == 0.0
    n, risk, value = f._shares("AAPL", 200.0, 190.0)             # 10 USD = 8.62 EUR per share -> 1 share
    assert n == 1 and abs(risk - 10 / cc.EURUSD) < 0.01 and abs(value - 200 / cc.EURUSD) < 0.01


def test_telegram_marks_untradable_signal_as_skip():
    sig = f.F3Signal("TSLA", "Tesla", "2026-12-04", "neu", 400.0, 390.0, 350.0, 300.0, 340.0, None, None, None, 0, 0.0, 0.0, "USD")
    ok = f.F3Signal("RWE.DE", "RWE", "2026-12-04", "neu", 60.7, 60.0, 55.0, 50.0, 56.94, None, None, None, 3, 11.28, 182.1, "EUR")
    text = "\n".join(f.format_section([sig, ok], {}))
    assert "nicht handelbar: überspringen" in text and "Kauf zur Eröffnung" in text   # Tesla skipped, RWE bought
    assert "3 Stück · Risiko 11,28 € · Wert 182 €" in text
    assert text.count("Kauf zur Eröffnung") == 1
