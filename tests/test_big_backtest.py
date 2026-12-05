import pandas as pd

from src import backtest as bt
from src import big_backtest as bb
from src import big_universe as bu

HTML = """
<table><tr><th>Symbol</th><th>Security</th></tr>
<tr><td><a href="x">AAPL</a></td><td>Apple</td></tr>
<tr><td>BRK.B<sup>[1]</sup></td><td>Berkshire</td></tr>
<tr><td>bad symbol!</td><td>x</td></tr></table>
<table><tr><th>Company</th><th>Ticker</th></tr><tr><td>Microsoft</td><td>MSFT</td></tr></table>
"""


def test_parse_symbols_picks_symbol_column_and_converts_dots():
    assert bu.parse_symbols(HTML) == ["AAPL", "BRK-B"]


def test_parse_symbols_ticker_column_and_empty():
    assert bu.parse_symbols(HTML.split("</table>", 1)[1]) == ["MSFT"]
    assert bu.parse_symbols("<p>nothing</p>") == []


def tr(date, r, sym="X"):
    d = pd.Timestamp(date)
    return bt.Trade(sym, d, d + pd.Timedelta(days=5), 100.0, 100.0, 90.0, r)


def test_by_year_groups_by_entry_year():
    out = bb.by_year([tr("2022-03-01", 1.0), tr("2022-05-01", -1.0), tr("2023-01-02", 2.0)])
    assert list(out) == [2022, 2023] and out[2022].n == 2 and out[2023].avg_r == 2.0


def test_bootstrap_interval_contains_mean_and_is_narrow_for_constant():
    trades = [tr(f"2022-{m:02d}-10", 0.5) for m in range(1, 13) for _ in range(3)]
    lo, hi = bb.bootstrap_ci(trades)
    assert lo == hi == 0.5
    assert bb.bootstrap_ci([]) == (0.0, 0.0)


def test_decide_rules():
    s = lambda n, r: bt.Stats(n, r, 1.5, 0.5, r)
    assert bb.decide(s(200, 0.25), 0.05) == "Signal trägt"
    assert bb.decide(s(200, 0.25), -0.02) == "unklar"
    assert bb.decide(s(200, 0.10), 0.05) == "Edge zu schwach"
    assert bb.decide(s(10, 0.50), 0.2) == "unklar"


def test_parse_symbols_nested_table_and_nbsp_header():
    html = ("<table><tr><td><table><tr><th>Ticker&nbsp;symbol</th><th>Company</th></tr>"
            "<tr><th>ADBE</th><td>Adobe</td></tr><tr><td>ABNB</td><td>Airbnb</td></tr></table></td></tr></table>")
    assert bu.parse_symbols(html) == ["ADBE", "ABNB"]
    assert "Zeilen" in bu.describe_tables(html)
