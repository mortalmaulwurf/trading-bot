import datetime as dt

import numpy as np
import pandas as pd
import pytest

from src import big_universe, dip_scan as dip, market_data as md
from src import signal_features as sf
from src import universe_snapshot as us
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
    monkeypatch.setattr(sf, "update_features", lambda w, s, j, sectors=None: orig_update(w, s, j, feature_path, sectors))
    monkeypatch.setattr(us, "snapshot", lambda today: us.SnapshotResult({"AAA": "Energy"}, baseline=True, fresh=True))
    monkeypatch.setattr(big_universe, "load_big_universe", lambda: ["AAA"])
    monkeypatch.setattr(wp, "get_telegram_credentials", lambda: (None, None))
    monkeypatch.setattr(md, "load_universe", lambda symbols, **kw: (
        {s: daily_frame(0.05 if s == "SPY" else 0.1, spike=s != "SPY") for s in symbols}, []))

    assert wp.run_paper(dt.date(2026, 12, 5)) == 0
    assert [r["symbol"] for r in orig_read(journal_path)] == ["AAA"]        # SPY is never a signal
    rows = sf.read_features(feature_path)
    assert [r["symbol"] for r in rows] == ["AAA"] and rows[0]["spy_stage2"] == "1" and rows[0]["sector"] == "Energy"
    out = capsys.readouterr().out
    assert "Markt: S&P 500 in Phase 2: ja" in out and "AAA" in out and "Energy" in out
    assert "Indexliste erstmals gespeichert" in out


def test_sector_columns_and_cluster_count():
    data = {"A": weekly(n=80), "B": weekly(n=80), "C": weekly(n=80)}
    d = last_date(data["A"])
    sectors = {"A": "Energy", "B": "Energy", "C": "Utilities"}
    feats = {f.symbol: f for f in sf.build_features([(d, "A"), (d, "B"), (d, "C")], data, weekly(n=80, spike_last=False), sectors)}
    assert feats["A"].sector == "Energy" and feats["A"].sector_signals_week == 2 and feats["C"].sector_signals_week == 1
    unknown = sf.build_features([(d, "A")], data, weekly(n=80, spike_last=False))[0]
    assert unknown.sector == "" and unknown.sector_signals_week == 0


def test_old_feature_file_gets_new_columns_without_losing_rows(tmp_path):
    path = tmp_path / "f.csv"
    old_cols = sf.FEATURE_COLUMNS[:-4]
    path.write_text(";".join(old_cols) + "\n" + ";".join(["2026-11-27", "OLD"] + ["1"] * (len(old_cols) - 2)) + "\n", encoding="utf-8-sig")
    data = {"A": weekly(n=80)}
    feats = sf.build_features([(last_date(data["A"]), "A")], data, weekly(n=80, spike_last=False), {"A": "Energy"})
    assert sf.append_features(feats, path) == 1
    rows = sf.read_features(path)
    assert [r["symbol"] for r in rows] == ["OLD", "A"] and rows[0]["sector"] == "" and rows[1]["sector"] == "Energy"
    assert path.read_text(encoding="utf-8-sig").splitlines()[0].split(";") == sf.FEATURE_COLUMNS


def sig(symbol, vol=3.0):
    return wp.WSignal("2026-12-04", symbol, 100.0, 95.0, 90.0, 92.0, vol)


def test_message_shows_sector_cluster_and_taken_sector_warning():
    sectors = {"A": "Energy", "B": "Energy", "C": "Energy", "D": "Utilities"}
    signals = [sig("A"), sig("B"), sig("C"), sig("D")]
    taken = [({"strategy": "weinstein", "symbol": "X", "date": "2026-11-27", "decision": "genommen"},
              wp.Follow("offen", 90.0, None, 0.4))]
    msg = wp.format_message(signals, taken, dt.date(2026, 12, 5), None, {**sectors, "X": "Utilities"}, ["Index-Änderungen: neu ZZZ · raus –"])
    assert "Sektor-Häufung: Energy 3 von 4 Signalen" in msg and "Index-Änderungen: neu ZZZ" in msg
    d_line = next(line for line in msg.splitlines() if line.startswith("• D:"))
    a_line = next(line for line in msg.splitlines() if line.startswith("• A:"))
    assert "⚠ Sektor schon belegt" in d_line and "Utilities" in d_line and "⚠" not in a_line


def test_taken_but_closed_or_untaken_positions_do_not_block_a_sector():
    sectors = {"A": "Energy", "X": "Energy"}
    closed = [({"strategy": "weinstein", "symbol": "X", "date": "d", "decision": "genommen"}, wp.Follow("geschlossen", 1.0, 2.0, 1.0))]
    skipped = [({"strategy": "weinstein", "symbol": "X", "date": "d", "decision": "verworfen"}, wp.Follow("offen", 1.0, None, 0.1))]
    assert wp.held_sectors(closed, sectors) == set() and wp.held_sectors(skipped, sectors) == set()
    assert wp.held_sectors([({"symbol": "X", "decision": "genommen"}, wp.Follow("wartet"))], sectors) == {"Energy"}


def test_old_rows_without_sector_get_it_filled_and_counted(tmp_path):
    path = tmp_path / "f.csv"
    base = dict(spy_stage2=0, spy_slope_pct=0.1, breadth_pct=50.0, signals_week=3, mansfield_rs=0.1,
                stop_pct=10.0, high_age_weeks=1, volume_x=1.5)
    feats = [sf.SignalFeatures(date="2026-12-04", symbol=s, **base) for s in ("AAA", "BBB", "CCC")]
    sf.append_features(feats, path)
    filled = sf.fill_missing_sectors({"AAA": "Health Care", "BBB": "Health Care", "CCC": "Energy"}, path)
    rows = {r["symbol"]: r for r in sf.read_features(path)}
    assert filled == 3
    assert rows["AAA"]["sector"] == "Health Care" and rows["AAA"]["sector_signals_week"] == "2"
    assert rows["CCC"]["sector_signals_week"] == "1"
    assert sf.fill_missing_sectors({"AAA": "Utilities"}, path) == 0          # filled rows are never overwritten
    assert sf.read_features(path)[0]["sector"] == "Health Care"


def test_tradability_and_fee_in_r():
    assert sf.tradability("BIIB", 301.54, 215.73) == (0, None)             # 1 share risks far more than 15 EUR
    shares, fee_r = sf.tradability("GEN", 32.27, 20.34)                     # (32.27 - 20.34) / 1.16 = 10.28 EUR per share
    assert shares == 1 and fee_r == pytest.approx(2 / 10.284, abs=0.001)
    assert sf.tradability("X.DE", 100.0, 100.0) == (0, None)


def test_old_rows_get_shares_and_fee_from_the_journal(tmp_path):
    path = tmp_path / "f.csv"
    base = dict(spy_stage2=0, spy_slope_pct=0.1, breadth_pct=50.0, signals_week=2, mansfield_rs=0.1,
                stop_pct=10.0, high_age_weeks=1, volume_x=1.5)
    sf.append_features([sf.SignalFeatures(date="2026-12-04", symbol=s, **base) for s in ("GEN", "BIIB")], path)
    journal = [{"strategy": sf.STRATEGY, "date": "2026-12-04", "symbol": "GEN", "close": "32,27", "stop": "20,34"},
               {"strategy": sf.STRATEGY, "date": "2026-12-04", "symbol": "BIIB", "close": "301,54", "stop": "215,73"}]
    for r in sf.read_features(path):                      # simulate rows from before the columns existed
        assert r["shares"] == "0"
    rows = sf.read_features(path)
    for r in rows:
        r["shares"] = ""
    sf._rewrite(path, rows)
    assert sf.fill_missing_tradability(journal, path) == 2
    got = {r["symbol"]: r for r in sf.read_features(path)}
    assert got["GEN"]["shares"] == "1" and got["GEN"]["fee_r"] == "0,194"
    assert got["BIIB"]["shares"] == "0" and got["BIIB"]["fee_r"] == ""
    assert sf.fill_missing_tradability(journal, path) == 0   # filled rows stay untouched
