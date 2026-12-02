import datetime as dt
import json

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from src import dashboard_data as dd
from src import dip_scan as d
from src import webapp
from src.weekly_scan import scan

TODAY = dt.date(2026, 11, 27)


def bars(prices, end="2026-11-27"):
    idx = pd.bdate_range(end=end, periods=len(prices))
    p = np.asarray(prices, float)
    return pd.DataFrame({"Open": p, "High": p * 1.005, "Low": p * 0.995, "Close": p, "Volume": 1e6}, index=idx)


def cand(symbol="AAA", date="2026-11-27"):
    return d.DipCandidate(date, symbol, "Aaa", 100, 110, 9.1, "Jahr POC", 99.5, -0.5, 95, "Jahr VAH", 115, 3.0)


def test_position_size_rounds_down_and_reports_real_risk():
    assert dd.position_size(188.66, 183.04) == (2, 11.24)
    assert dd.position_size(100, 100) == (0, 0.0)


def test_snapshot_contains_chart_data_and_is_json(tmp_path):
    data = {"AAA": bars(np.linspace(50, 150, 400)), "SPY": bars(np.linspace(100, 110, 400))}
    names = {"AAA": "Aaa", "SPY": "S&P"}
    result = d.DipResult([cand()], {"Universum": 2}, ())
    snap = dd.build_snapshot(data, scan(data, names, TODAY), result, [], TODAY)
    c = snap["candidates"][0]
    assert len(c["bars"]) == dd.CHART_BARS and c["shares"] == 3 and c["profile"] and c["sma30w"]
    assert snap["weekly"] and len(snap["weekly"][0]["spark"]) == dd.SPARK_WEEKS
    dd.write_snapshot(snap, tmp_path / "s.json")
    assert json.loads((tmp_path / "s.json").read_text())["date"] == "2026-11-27"


def client(tmp_path):
    webapp.app.state.snapshot_path = tmp_path / "s.json"
    webapp.app.state.journal_path = tmp_path / "j.csv"
    return TestClient(webapp.app)


def test_snapshot_missing_gives_helpful_404(tmp_path):
    r = client(tmp_path).get("/api/snapshot")
    assert r.status_code == 404 and "update.sh" in r.json()["detail"]


def test_index_and_security_headers(tmp_path):
    r = client(tmp_path).get("/")
    assert r.status_code == 200 and "Trading-Bot" in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]


def test_journal_roundtrip(tmp_path):
    c = client(tmp_path)
    d.append_journal([cand("AAA"), cand("BBB")], tmp_path / "j.csv")
    r = c.post("/api/journal", json={"date": "2026-11-27", "symbol": "BBB", "decision": "verworfen", "reason": "zu  viel\nVolumen"})
    assert r.status_code == 200
    rows = {x["symbol"]: x for x in c.get("/api/journal").json()}
    assert rows["BBB"]["decision"] == "verworfen" and rows["BBB"]["reason"] == "zu viel Volumen"
    assert rows["AAA"]["decision"] == "" and rows["AAA"]["close"] == "100"


def test_journal_rejects_bad_input(tmp_path):
    c = client(tmp_path)
    d.append_journal([cand("AAA")], tmp_path / "j.csv")
    assert c.post("/api/journal", json={"date": "2026-11-27", "symbol": "AAA", "decision": "kaufen"}).status_code == 422
    assert c.post("/api/journal", json={"date": "2026-11-27", "symbol": "ZZZ", "decision": "genommen"}).status_code == 404
    assert c.post("/api/journal", json={"date": "x", "symbol": "AAA", "decision": "genommen"}).status_code == 422
