import datetime as dt

import numpy as np
import pandas as pd
import pytest

from src import big_universe, dip_scan as dip, market_data as md
from src import signal_features as sf
from src import weinstein_paper as wp
from tests.test_weinstein_backtest import weekly


def falling(n=80):
    df = weekly(n=n, spike_last=False)
    shift = 200 - 100 - 2 * (df["Close"] - 100)  # mirror the rising line into a falling one
    for col in ("Open", "High", "Low", "Close"):
        df[col] = df[col] + shift
    return df


def flat(n=80):
    df = weekly(n=n, spike_last=False)
    for col in ("Open", "High", "Low", "Close"):
        df[col] = 100.0
    return df


def last_date(df):
    return f"{df.index[-1]:%Y-%m-%d}"


def test_stage2_series_nan_while_history_is_short_then_true_in_uptrend():
    s = sf.stage2_series(weekly(n=60))
    assert s.iloc[:33].isna().all() and s.iloc[-1] == 1.0
    assert sf.stage2_series(falling()).iloc[-1] == 0.0


def test_market_state_trend_and_breadth():
    data = {"A": weekly(n=80), "B": weekly(n=80), "C": falling()}
    up = sf.market_state(data, weekly(n=80, spike_last=False), last_date(data["A"]), signals_week=2)
    assert up is not None and up.spy_stage2 and up.spy_slope_pct > 0
    assert up.breadth_pct == pytest.approx(66.7) and up.breadth_n == 3 and up.signals_week == 2
    assert sf.market_state(data, flat(), last_date(data["A"]), 0).spy_stage2 is False


def test_market_state_none_when_data_is_missing():
    data = {"A": weekly(n=80)}
    assert sf.market_state(data, weekly(n=20, spike_last=False), last_date(data["A"]), 0) is None
    assert sf.market_state(data, weekly(n=80, spike_last=False), "2031-01-04", 0) is None


def test_signal_features_values():
    w = weekly(n=80)
    market = sf.market_state({"AAA": w}, flat(), last_date(w), 1)
    f = sf.signal_features(w, flat(), "AAA", last_date(w), market)
    assert f is not None
    assert f.volume_x == pytest.approx(3.0) and f.high_age_weeks == 1 and f.spy_stage2 == 0
    stop = float(w["Low"].iloc[-10:].min())
    assert f.stop_pct == pytest.approx((w["Close"].iloc[-1] - stop) / w["Close"].iloc[-1] * 100, abs=0.01)
    assert f.mansfield_rs is not None and f.mansfield_rs > 0      # rising stock against a flat market


def test_high_age_counts_weeks_since_the_26_week_high():
    w = weekly(n=80)
    w.iloc[-5, w.columns.get_loc("High")] = 1000.0
    market = sf.market_state({"AAA": w}, flat(), last_date(w), 1)
    assert sf.signal_features(w, flat(), "AAA", last_date(w), market).high_age_weeks == 4


def test_features_use_no_future_data():
    data = {"A": weekly(n=80), "B": falling()}
    spy = weekly(n=80, spike_last=False)
    date = f"{data['A'].index[60]:%Y-%m-%d}"
    before = sf.build_features([(date, "A")], data, spy)

    def wrecked(df):
        df = df.copy()
        df.iloc[61:, df.columns.get_indexer(["Open", "High", "Low", "Close"])] = 1.0
        return df

    after = sf.build_features([(date, "A")], {k: wrecked(v) for k, v in data.items()}, wrecked(spy))
    assert before and before == after


def test_build_features_skips_unknown_symbol_and_short_history():
    data = {"A": weekly(n=80), "NEW": weekly(n=30)}
    spy = weekly(n=80, spike_last=False)
    d = last_date(data["A"])
    assert [f.symbol for f in sf.build_features([(d, "A"), (d, "GONE"), (d, "NEW")], data, spy)] == ["A"]


def test_csv_roundtrip_dedupes_and_uses_decimal_comma(tmp_path):
    path = tmp_path / "f.csv"
    data = {"A": weekly(n=80)}
    feats = sf.build_features([(last_date(data["A"]), "A")], data, weekly(n=80, spike_last=False))
    assert sf.append_features(feats, path) == 1 and sf.append_features(feats, path) == 0
    text = path.read_text(encoding="utf-8-sig")
    assert text.splitlines()[0].split(";") == sf.FEATURE_COLUMNS and "," in text.splitlines()[1]
    table = sf.load_feature_table(path)
    assert len(table) == 1 and table["breadth_pct"].dtype == float and table["volume_x"].iloc[0] == pytest.approx(3.0)


def test_update_features_adds_new_and_backfills_old_signals_once(tmp_path):
    path = tmp_path / "f.csv"
    data = {"A": weekly(n=80), "B": weekly(n=80, spike_last=False)}
    spy = weekly(n=80, spike_last=False)
    new, old = last_date(data["A"]), f"{data['A'].index[-10]:%Y-%m-%d}"
    journal = [{"date": new, "symbol": "A", "strategy": "weinstein"},
               {"date": old, "symbol": "B", "strategy": "weinstein"},
               {"date": new, "symbol": "B", "strategy": "dip"}]       # other strategies are ignored
    market, added = sf.update_features(data, spy, journal, path)
    assert added == 2 and market is not None and market.signals_week == 1
    assert sf.update_features(data, spy, journal, path)[1] == 0
    assert {(r["date"], r["symbol"]) for r in sf.read_features(path)} == {(new, "A"), (old, "B")}


def test_market_line_and_message_contains_it():
    data = {"A": weekly(n=80)}
    m = sf.market_state(data, weekly(n=80, spike_last=False), last_date(data["A"]), 1)
    assert "Phase 2: ja" in sf.format_market_line(m)
    msg = wp.format_message([], [], dt.date(2026, 12, 5), m)
    assert "Markt:" in msg and "Keine neuen Signale" in msg
    assert "Markt:" not in wp.format_message([], [], dt.date(2026, 12, 5))


def daily_frame(slope, spike=False, periods=500):
    idx = pd.bdate_range(end="2026-12-04", periods=periods)
    c = 100 + slope * np.arange(periods)
    vol = np.full(periods, 100.0)
    if spike:
        vol[-5:] = 300.0
    return pd.DataFrame({"Open": c, "High": c + 0.1, "Low": c - 0.1, "Close": c, "Volume": vol}, index=idx)


def test_run_paper_writes_journal_and_features_and_keeps_spy_out_of_the_signals(tmp_path, monkeypatch, capsys):
    journal_path, feature_path = tmp_path / "j.csv", tmp_path / "f.csv"
    orig_append, orig_read, orig_update = dip.append_journal, dip.read_journal, sf.update_features
    monkeypatch.setattr(dip, "append_journal", lambda rows, strategy: orig_append(rows, journal_path, strategy))
    monkeypatch.setattr(dip, "read_journal", lambda: orig_read(journal_path))
    monkeypatch.setattr(sf, "update_features", lambda w, s, j: orig_update(w, s, j, feature_path))
    monkeypatch.setattr(big_universe, "load_big_universe", lambda: ["AAA"])
    monkeypatch.setattr(wp, "get_telegram_credentials", lambda: (None, None))
    monkeypatch.setattr(md, "load_universe", lambda symbols, **kw: (
        {s: daily_frame(0.05 if s == "SPY" else 0.1, spike=s != "SPY") for s in symbols}, []))

    assert wp.run_paper(dt.date(2026, 12, 5)) == 0
    assert [r["symbol"] for r in orig_read(journal_path)] == ["AAA"]        # SPY is never a signal
    rows = sf.read_features(feature_path)
    assert [r["symbol"] for r in rows] == ["AAA"] and rows[0]["spy_stage2"] == "1"
    assert "Markt: S&P 500 in Phase 2: ja" in capsys.readouterr().out
