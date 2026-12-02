import datetime as dt

import numpy as np
import pandas as pd
import pytest

from src import market_data as md

TODAY = dt.date(2026, 11, 30)


def make_bars(n=400, end=TODAY, start_price=100.0):
    idx = pd.bdate_range(end=pd.Timestamp(end), periods=n)
    close = start_price + np.arange(n) * 0.1
    return pd.DataFrame(
        {"Open": close - 0.2, "High": close + 1, "Low": close - 1, "Close": close, "Volume": 1_000_000.0},
        index=idx,
    )


def test_validate_clean_data_has_no_issues():
    assert md.validate(make_bars(), "X", today=TODAY) == []


def test_validate_flags_stale_short_and_bad_ohlc():
    stale = md.validate(make_bars(end=dt.date(2026, 11, 10)), "X", today=TODAY)
    assert any("Tage alt" in i.message and i.severity == "error" for i in stale)
    short = md.validate(make_bars(n=100), "X", today=TODAY)
    assert any("Tageskerzen" in i.message for i in short)
    bad = make_bars()
    bad.iloc[-3, bad.columns.get_loc("High")] = 1.0
    assert any("OHLC" in i.message for i in md.validate(bad, "X", today=TODAY))


def test_validate_flags_split_jump_and_gap():
    df = make_bars()
    df.iloc[200:, :4] = df.iloc[200:, :4] / 2
    assert any("Split" in i.message for i in md.validate(df, "X", today=TODAY))
    gapped = df.drop(df.index[100:110])
    assert any("Lücke" in i.message for i in md.validate(gapped, "X", today=TODAY))


def test_load_history_writes_cache_and_updates_incrementally(tmp_path):
    calls = []

    def src(symbol, start):
        calls.append(start)
        return make_bars()[lambda d: d.index >= pd.Timestamp(start)]

    df, issues = md.load_history("X", cache_dir=tmp_path, fetchers=[src], today=TODAY)
    assert issues == [] and len(df) > 250 and (tmp_path / "X.csv").exists()
    df2, _ = md.load_history("X", cache_dir=tmp_path, fetchers=[src], today=TODAY)
    assert calls[1] > calls[0]  # second run only asks for the recent days
    assert df2.index.is_unique and len(df2) == len(df)


def test_load_history_falls_back_to_second_source(tmp_path):
    def broken(symbol, start):
        raise RuntimeError("Yahoo down")

    df, issues = md.load_history("X", cache_dir=tmp_path, fetchers=[broken, lambda s, d: make_bars()], today=TODAY)
    assert not df.empty and issues == []


def test_load_history_uses_cache_when_all_sources_fail(tmp_path):
    md.load_history("X", cache_dir=tmp_path, fetchers=[lambda s, d: make_bars()], today=TODAY)

    def broken(symbol, start):
        raise RuntimeError("offline")

    df, issues = md.load_history("X", cache_dir=tmp_path, fetchers=[broken], today=TODAY)
    assert not df.empty and any("Cache" in i.message for i in issues)


def test_load_history_raises_without_cache_or_source(tmp_path):
    with pytest.raises(md.DataError):
        md.load_history("X", cache_dir=tmp_path, fetchers=[lambda s, d: pd.DataFrame()], today=TODAY)


def test_load_universe_skips_error_symbols_and_reports(tmp_path):
    def src(symbol, start):
        return make_bars() if symbol == "OK" else pd.DataFrame()

    data, issues = md.load_universe(["OK", "BAD"], cache_dir=tmp_path, fetchers=[src], today=TODAY)
    assert list(data) == ["OK"] and issues[0].symbol == "BAD"
    assert "BAD" in md.format_issues(issues) and md.format_issues([]) == ""


def test_to_weekly_aggregates_ohlcv():
    daily = make_bars(n=10, end=dt.date(2026, 11, 27))  # ends on a Friday
    weekly = md.to_weekly(daily)
    last = weekly.iloc[-1]
    week = daily.iloc[-5:]
    assert last["Open"] == week["Open"].iloc[0] and last["Close"] == week["Close"].iloc[-1]
    assert last["High"] == week["High"].max() and last["Volume"] == week["Volume"].sum()


def test_stooq_symbol_mapping():
    assert md.stooq_symbol("PG") == "pg.us"
    assert md.stooq_symbol("SIE.DE") == "sie.de"


def test_drop_unfinished_bar_respects_exchange_close():
    import datetime as _dt
    import pandas as _pd
    from src import market_data as _md

    idx = _pd.to_datetime(["2026-12-01", "2026-12-02"])
    df = _pd.DataFrame({"Close": [1.0, 2.0]}, index=idx)
    utc = _dt.timezone.utc
    midday = _dt.datetime(2026, 12, 2, 14, 0, tzinfo=utc)      # 15:00 Berlin, 09:00 New York
    evening = _dt.datetime(2026, 12, 2, 21, 30, tzinfo=utc)    # 22:30 Berlin, 16:30 New York
    assert len(_md.drop_unfinished_bar("SAP.DE", df, midday)) == 1
    assert len(_md.drop_unfinished_bar("AAPL", df, midday)) == 1
    assert len(_md.drop_unfinished_bar("SAP.DE", df, evening)) == 2
    assert len(_md.drop_unfinished_bar("AAPL", df, evening)) == 2
    next_morning = _dt.datetime(2026, 12, 3, 7, 0, tzinfo=utc)  # older bar is never touched
    assert len(_md.drop_unfinished_bar("AAPL", df, next_morning)) == 2


def test_broken_last_bar_is_dropped_with_warning_not_error(tmp_path):
    bars = make_bars()
    bars.iloc[-1, bars.columns.get_loc("High")] = bars["Low"].iloc[-1] * 0.5  # High below Low
    df, issues = md.load_history("X", cache_dir=tmp_path, fetchers=[lambda s, d: bars.copy()], today=TODAY)
    assert len(df) == len(bars) - 1
    assert not any(i.severity == "error" for i in issues)
    assert any("unvollständig" in i.message for i in issues)
