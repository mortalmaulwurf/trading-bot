import csv
import datetime as dt

import numpy as np
import pandas as pd

from src import dip_scan as d

TODAY = dt.date(2026, 11, 27)


def bars(prices, end="2026-11-27", volume=1e6):
    idx = pd.bdate_range(end=end, periods=len(prices))
    p = np.asarray(prices, float)
    return pd.DataFrame({"Open": p, "High": p * 1.005, "Low": p * 0.995, "Close": p, "Volume": volume}, index=idx)


def uptrend_then_dip(dip=0.08, n=500):
    base = np.linspace(50, 150, n)
    base[-5:] = base[-6] * (1 - dip)  # sharp drop in the last 5 days
    return base


def test_no_dip_is_rejected_at_first_stage():
    cand, stage = d.evaluate_symbol("X", "X", bars(np.linspace(50, 150, 500)))
    assert cand is None and stage == "dip"


def test_dip_far_from_any_zone_is_rejected_at_zone_stage(monkeypatch):
    daily = bars(uptrend_then_dip(0.08))
    close = float(daily["Close"].iloc[-1])
    fake = d.Zones(close, daily.index[0], [d.Level("Jahr POC", close * 0.9), d.Level("Jahr VAH", close * 1.2)])
    monkeypatch.setattr(d, "compute_zones", lambda _df: fake)
    cand, stage = d.evaluate_symbol("X", "X", daily)
    assert cand is None and stage == "zone"


def test_candidate_when_close_sits_on_a_zone_with_room_above(monkeypatch):
    daily = bars(uptrend_then_dip(0.08))
    close = float(daily["Close"].iloc[-1])
    zs = d.compute_zones(daily)
    fake = d.Zones(close, zs.move_start, [d.Level("Jahr POC", close * 0.996), d.Level("Jahr VAH", close * 1.12)])
    monkeypatch.setattr(d, "compute_zones", lambda _df: fake)
    cand, stage = d.evaluate_symbol("X", "X", daily)
    assert stage == "ok" and cand is not None
    assert cand.target_name == "Jahr VAH"
    assert cand.stop < close and cand.crv >= d.MIN_CRV and cand.dip_pct >= d.DIP_MIN_PCT


def test_crv_below_minimum_is_rejected(monkeypatch):
    daily = bars(uptrend_then_dip(0.08))
    close = float(daily["Close"].iloc[-1])
    zs = d.compute_zones(daily)
    fake = d.Zones(close, zs.move_start, [d.Level("Jahr POC", close * 0.995), d.Level("Jahr VAH", close + 1.1 * d.atr(daily))])
    monkeypatch.setattr(d, "compute_zones", lambda _df: fake)
    cand, stage = d.evaluate_symbol("X", "X", daily)
    assert stage == "crv" and cand is not None and cand.crv < d.MIN_CRV


def test_atr_of_constant_range():
    df = bars(np.full(30, 100.0))
    assert abs(d.atr(df) - 1.0) < 1e-6  # High 0.5 % above, Low 0.5 % below


def test_dip_scan_funnel_counts(monkeypatch):
    up = bars(np.linspace(50, 150, 500))
    bench = bars(np.linspace(100, 110, 500))
    res = d.dip_scan({"AAA": up, "SPY": bench}, {"AAA": "Aaa", "SPY": "S&P"}, TODAY)
    assert res.funnel["Universum"] == 2
    assert res.funnel["Phase 2 + RS"] == 1
    assert res.funnel["Rücksetzer"] == 0 and res.candidates == []


def test_message_without_candidates():
    msg = d.format_message(d.DipResult([], {"Universum": 3}), [], TODAY)
    assert "kein Wert" in msg


def cand(symbol="AAA", date="2026-11-27"):
    return d.DipCandidate(date, symbol, "Aaa", 100, 110, 9.1, "Jahr POC", 100.5, 0.5, 95, "Jahr VAH", 115, 3.0)


def test_journal_is_idempotent_and_keeps_manual_entries(tmp_path):
    path = tmp_path / "j.csv"
    assert d.append_journal([cand("AAA"), cand("BBB")], path) == 2
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig"), delimiter=";"))
    rows[0]["decision"] = "skip"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=d.JOURNAL_COLUMNS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    assert d.append_journal([cand("AAA"), cand("CCC")], path) == 1
    out = list(csv.DictReader(open(path, encoding="utf-8-sig"), delimiter=";"))
    assert [r["symbol"] for r in out] == ["AAA", "BBB", "CCC"]
    assert out[0]["decision"] == "skip"


def test_telegram_error_log_does_not_leak_token(monkeypatch, caplog):
    import requests
    from src import notifier

    def boom(url, **kw):
        raise requests.RequestException(f"403 Client Error: Forbidden for url: {url}")

    monkeypatch.setattr(notifier.requests, "post", boom)
    assert notifier.send_telegram_message("SECRET123", "1", "x") is False
    assert "SECRET123" not in caplog.text


def test_message_lists_near_misses_separately():
    near = d.DipCandidate("2026-11-27", "BBB", "Bbb", 100, 110, 9.1, "Jahr POC", 100.5, 0.5, 95, "Jahr VAH", 104, 0.8)
    msg = d.format_message(d.DipResult([], {"Universum": 3}, (near,)), [], TODAY)
    assert "Knapp verfehlt: Bbb 0,8" in msg and "kein Wert" in msg


def test_cluster_levels_close_above_are_skipped_as_target(monkeypatch):
    daily = bars(uptrend_then_dip(0.08))
    close = float(daily["Close"].iloc[-1])
    one_atr = d.atr(daily)
    fake = d.Zones(close, daily.index[0], [
        d.Level("30-W-Linie", close * 0.997),                  # support zone
        d.Level("Jahr POC", close + 0.3 * one_atr),            # same cluster, no target
        d.Level("Jahr VAH", close + 8 * one_atr),              # real target
    ])
    monkeypatch.setattr(d, "compute_zones", lambda _df: fake)
    cand, stage = d.evaluate_symbol("X", "X", daily)
    assert cand is not None and cand.target_name == "Jahr VAH"


def test_zone_above_close_is_resistance_not_support(monkeypatch):
    daily = bars(uptrend_then_dip(0.08))
    close = float(daily["Close"].iloc[-1])
    fake = d.Zones(close, daily.index[0], [d.Level("Jahr VAH", close * 1.011), d.Level("Bewegung VAH", close * 1.2)])
    monkeypatch.setattr(d, "compute_zones", lambda _df: fake)
    cand, stage = d.evaluate_symbol("X", "X", daily)
    assert cand is None and stage == "zone"


def test_journal_uses_semicolon_and_decimal_comma(tmp_path):
    path = tmp_path / "j.csv"
    d.append_journal([cand("AAA")], path)
    text = path.read_text(encoding="utf-8-sig")
    assert text.splitlines()[0].startswith("date;symbol;")
    assert ";9,1;" in text


def test_message_shows_candidate_block_in_german_format():
    msg = d.format_message(d.DipResult([cand()], {"a": 36, "b": 12, "c": 8, "d": 6, "e": 1}), [], TODAY)
    assert "🟢 *Aaa* `AAA` – CRV 3,0" in msg and "Stop 95,00 (-5,0 %)" in msg
    assert "36 Werte → 12 im Trend" in msg


def test_legacy_comma_journal_is_migrated(tmp_path):
    path = tmp_path / "j.csv"
    path.write_text(
        ",".join(d.JOURNAL_COLUMNS) + "\n"
        "2026-11-30,MSFT,Microsoft,487.2,520.0,6.3,Jahr VAH,482.17,-1.0,469.21,Bewegung POC,492.67,0.3,,\n",
        encoding="utf-8",
    )
    assert d.append_journal([cand("AAA")], path) == 1
    rows = d.read_journal(path)
    assert [r["symbol"] for r in rows] == ["MSFT", "AAA"]
    assert rows[0]["close"] == "487,2" and rows[0]["zone"] == "Jahr VAH"
