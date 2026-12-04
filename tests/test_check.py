import datetime as dt

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src import check as c
from src import market_data as md
from src import webapp


def bars(prices, end="2026-12-01"):
    idx = pd.bdate_range(end=end, periods=len(prices))
    p = np.asarray(prices, float)
    return pd.DataFrame({"Open": p, "High": p * 1.005, "Low": p * 0.995, "Close": p, "Volume": 1e6}, index=idx)


def base(n=400):
    return list(np.linspace(60, 100, n - 40)) + [100.0] * 40


def make_loader(series, issues=()):
    def loader(symbols):
        data = {s: bars(series[s]) for s in symbols if s in series}
        return data, [i for i in issues]
    return loader


NO_EARN = lambda syms, today, **kw: {s: None for s in syms}  # noqa: E731
BENCH = {"SPY": list(np.linspace(100, 110, 400))}


def run(series, symbol="XYZ", **kw):
    return c.check_symbol(symbol, loader=make_loader({**BENCH, **series}), earnings_fn=NO_EARN,
                          today=dt.date(2026, 12, 1), universe={}, **kw)


def test_fresh_breakout_gives_f3_signal_and_explains_dip():
    res = run({"XYZ": base() + [103.0]})
    assert res["f3"]["status"] == "neu" and res["f3"]["signal"]["stop"] < res["close"]
    assert all(ch["ok"] for ch in res["f3"]["checks"])
    assert res["dip"]["candidate"] is None and res["dip"]["stage"] == "dip"
    assert res["dip"]["checks"][1]["ok"] is False and res["dip"]["checks"][2]["ok"] is None
    assert res["in_universe"] is False and res["trend_ok"] is True


def test_no_setup_lists_failed_rules():
    res = run({"XYZ": base()})
    assert res["f3"]["status"] == "keins" and res["f3"]["signal"] is None
    assert res["f3"]["checks"][0]["ok"] is False and "20-Tage-Hoch" in res["f3"]["text"]


def test_downtrend_below_200_day_line():
    res = run({"XYZ": list(np.linspace(150, 60, 400))})
    assert res["f3"]["checks"][1]["ok"] is False and res["stage"] == 4 and res["trend_ok"] is False


def test_unknown_symbol_and_bad_format():
    with pytest.raises(c.CheckError, match="keine Kursdaten"):
        c.check_symbol("NOPE", loader=make_loader(BENCH, [md.DataIssue("NOPE", "error", "leer")]),
                       earnings_fn=NO_EARN, universe={})
    for bad in ("", "a b", "x;rm", "A" * 30):
        with pytest.raises(c.CheckError, match="Ungültiges Kürzel"):
            c.normalize_symbol(bad)


def test_too_little_history():
    with pytest.raises(c.CheckError, match="Historie"):
        run({"XYZ": list(np.linspace(50, 60, 100))})


def test_earnings_warning_and_text_output():
    soon = lambda syms, today, **kw: {s: dt.date(2026, 12, 3) for s in syms}  # noqa: E731
    res = c.check_symbol("xyz", loader=make_loader({**BENCH, "XYZ": base() + [103.0]}), earnings_fn=soon,
                         today=dt.date(2026, 12, 1), universe={"XYZ": "Xyz AG"})
    assert res["symbol"] == "XYZ" and res["name"] == "Xyz AG" and res["earnings_warning"]
    text = c.format_text(res)
    assert "Neuer Ausbruch" in text and "✅" in text and "Zahlen" in text and "Keine Anlageberatung" in text


def test_chart_data_only_on_request():
    assert "bars" not in run({"XYZ": base()})
    full = run({"XYZ": base()}, with_chart=True)
    assert full["bars"] and "levels" in full and "sma30w" in full


def test_cli_usage_and_error_exit(capsys):
    assert c.main([]) == 2
    assert c.main(["bad symbol"]) == 1
    assert "Ungültiges Kürzel" in capsys.readouterr().out


def test_api_check(tmp_path, monkeypatch):
    webapp.app.state.snapshot_path = tmp_path / "s.json"
    webapp.app.state.journal_path = tmp_path / "j.csv"
    monkeypatch.setattr(webapp, "check_symbol", lambda s, **kw: run({"XYZ": base() + [103.0]}, symbol=s, **kw))
    cl = TestClient(webapp.app)
    r = cl.get("/api/check", params={"symbol": "xyz"})
    assert r.status_code == 200 and r.json()["f3"]["status"] == "neu" and r.json()["bars"]
    assert cl.get("/api/check", params={"symbol": "a b"}).status_code == 422
    assert cl.get("/api/check").status_code == 422


def test_api_check_unknown_symbol_is_404(tmp_path, monkeypatch):
    def boom(s, **kw):
        raise c.CheckError("XYZ: keine Kursdaten")
    monkeypatch.setattr(webapp, "check_symbol", boom)
    r = TestClient(webapp.app).get("/api/check", params={"symbol": "XYZ"})
    assert r.status_code == 404 and "keine Kursdaten" in r.json()["detail"]
