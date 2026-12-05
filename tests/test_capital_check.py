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


def tr(sym, entry, stop, r, date="2025-01-02"):
    return bt.Trade(sym, pd.Timestamp(date), pd.Timestamp("2025-02-01"), entry, entry, stop, r)


def test_r_stats_and_split_verdict():
    cheap = [tr("A.DE", 60, 56, 0.1 if i % 2 else -0.1) for i in range(40)]
    dear_better = [tr("B", 400, 340, 1.0 if i % 2 else -0.2) for i in range(40)]
    dear_same = [tr("B", 400, 340, 0.1 if i % 2 else -0.1) for i in range(40)]
    better = c.size_all(cheap + dear_better)
    same = c.size_all(cheap + dear_same)
    assert c.r_stats(c.size_all(cheap)).n == 40 and abs(c.r_stats(c.size_all(cheap)).avg_r) < 1e-9
    assert "besser" in c.r_verdict(better) and "Weglassen kostet" in c.r_verdict(better)
    assert "Weglassen ist vertretbar" in c.r_verdict(same)
    assert "zu wenige" in c.r_verdict(c.size_all(cheap[:10] + dear_same[:10]))


def test_r_block_has_euro_line_and_empty_is_safe():
    items = c.size_all([tr("A.DE", 60, 56, 1.0)] * 3 + [tr("B", 400, 340, -1.0)])
    text = "\n".join(c.r_block(items))
    assert "handelbar" in text and "€ je Signal" in text
    assert c.r_stats([]).n == 0 and c.welch_t([], []) == 0.0
