import pandas as pd

from src import backtest as bt
from src import capital_check as c

D = pd.Timestamp("2025-03-03")


def test_whole_shares_and_value():
    s = c.size_trade("RWE.DE", D, 60.70, 56.94)             # 15 / 3.76 = 3.99 -> 3 shares
    assert s.whole == 3 and s.status == "handelbar" and abs(s.value_eur - 182.1) < 0.1
    assert abs(s.real_risk_eur - 11.28) < 0.01 and abs(s.stop_pct - 6.19) < 0.01


def test_expensive_stock_has_no_whole_share():
    s = c.size_trade("TSLA", D, 400.0, 340.0)               # USD: one share risks 60/1.16 = 51.7 EUR
    assert s.whole == 0 and s.status == "kein ganzes Stück"
    assert abs(s.price_eur - 400 / c.EURUSD) < 1e-9


def test_too_large_position():
    s = c.size_trade("X.DE", D, 10.0, 9.6)                  # 4 % stop: 37 shares = 370 EUR
    assert s.whole == 37 and s.status == "handelbar"
    s2 = c.size_trade("X.DE", D, 10.0, 9.8)                 # 2 % stop: 75 shares = 750 EUR
    assert s2.status == "zu groß"


def trade(sym, entry, stop, date="2025-01-02"):
    return bt.Trade(sym, pd.Timestamp(date), pd.Timestamp("2025-02-01"), entry, entry, stop, 0.0)


def test_shares_and_verdict_thresholds():
    items = c.size_all([trade("A.DE", 60, 56)] * 8 + [trade("B", 400, 340)] * 2)
    assert abs(c.shares_of(items, "kein ganzes Stück") - 0.2) < 1e-9
    assert "Grauzone" in c.verdict(items)
    assert "relevant" in c.verdict(c.size_all([trade("B", 400, 340)] * 5 + [trade("A.DE", 60, 56)] * 5))
    assert "Ausnahme" in c.verdict(c.size_all([trade("A.DE", 60, 56)] * 19 + [trade("B", 400, 340)]))


def test_invalid_trades_are_skipped_and_empty_is_safe():
    assert c.size_all([trade("A.DE", 50, 55)]) == []
    assert c.shares_of([], "handelbar") == 0.0 and "keine Signale" in c._line("x", [])


def test_by_symbol_lists_only_symbols_with_problems():
    items = c.size_all([trade("A.DE", 60, 56)] * 3 + [trade("B", 400, 340)] * 2)
    rows = c.by_symbol(items)
    assert len(rows) == 1 and rows[0].strip().startswith("B ")
