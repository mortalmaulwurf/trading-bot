import datetime as dt

import pytest

from src import big_universe as bu
from src import universe_snapshot as us

HTML = """
<table><tr><th>Symbol</th><th>Security</th><th>GICS Sector</th><th>GICS Sub-Industry</th></tr>
<tr><td>AAPL</td><td>Apple</td><td>Information&nbsp;Technology</td><td>Hardware</td></tr>
<tr><td>BRK.B</td><td>Berkshire</td><td>Financials</td><td>Insurance</td></tr>
<tr><td>XOM</td><td>Exxon</td><td></td><td>Oil</td></tr></table>
"""


def test_parse_members_reads_sector_not_sub_industry():
    assert bu.parse_members(HTML) == [("AAPL", "Information Technology"), ("BRK-B", "Financials"), ("XOM", None)]
    assert bu.parse_symbols(HTML) == ["AAPL", "BRK-B", "XOM"]


def test_parse_members_without_sector_column():
    html = "<table><tr><th>Ticker</th><th>Company</th></tr><tr><td>MSFT</td><td>Microsoft</td></tr></table>"
    assert bu.parse_members(html) == [("MSFT", None)]


def lists(sp=500, ndx=100, sp_extra=(), sp_drop=()):
    spx = {f"S{i}": "Energy" for i in range(sp) if f"S{i}" not in sp_drop}
    spx.update({s: "Utilities" for s in sp_extra})
    return {"sp500": spx, "ndx100": {f"N{i}": "Technology" for i in range(ndx)} | {"S1": "ignored"}}


def run(tmp_path, data, day=dt.date(2026, 12, 5)):
    return us.snapshot(day, lambda: data, tmp_path / "live.json", tmp_path / "changes.csv")


def test_baseline_then_changes_are_logged_with_sector(tmp_path):
    first = run(tmp_path, lists())
    assert first.baseline and first.fresh and not first.added and len(first.members) == 600
    assert first.members["S1"] == "Energy"                          # the S&P sector wins over the Nasdaq entry
    assert not (tmp_path / "changes.csv").exists()
    second = run(tmp_path, lists(sp_extra=("NEW",), sp_drop=("S7",)), dt.date(2026, 12, 12))
    assert second.added == ("NEW",) and second.removed == ("S7",) and not second.baseline
    rows = (tmp_path / "changes.csv").read_text(encoding="utf-8-sig").splitlines()
    assert rows[0] == "date;symbol;change;sector" and "2026-12-12;NEW;neu;Utilities" in rows and "2026-12-12;S7;raus;Energy" in rows
    again = run(tmp_path, lists(sp_extra=("NEW",), sp_drop=("S7",)), dt.date(2026, 12, 12))
    assert not again.added and not again.removed and len((tmp_path / "changes.csv").read_text().splitlines()) == 3
    assert us.sector_map(tmp_path / "live.json")["NEW"] == "Utilities"


def test_implausible_count_keeps_the_last_good_state(tmp_path):
    run(tmp_path, lists())
    bad = run(tmp_path, lists(sp=300), dt.date(2026, 12, 12))
    assert not bad.fresh and len(bad.members) == 600 and "unplausibel" in bad.warnings[0] and "sp500: 300" in bad.warnings[0]
    assert us.read_live(tmp_path / "live.json")["date"] == "2026-12-05"


def test_first_run_with_bad_data_stores_nothing(tmp_path):
    bad = run(tmp_path, lists(sp=10))
    assert bad.members == {} and bad.warnings and not (tmp_path / "live.json").exists()


def test_too_many_changes_at_once_are_rejected(tmp_path):
    run(tmp_path, lists())
    broken = run(tmp_path, lists(sp_drop=tuple(f"S{i}" for i in range(20, 40))), dt.date(2026, 12, 12))
    assert not broken.fresh and "Änderungen" in broken.warnings[0] and len(broken.members) == 600
    assert not (tmp_path / "changes.csv").exists()


def test_fetch_error_returns_old_members_and_a_telegram_safe_warning(tmp_path):
    run(tmp_path, lists())

    def boom():
        raise RuntimeError("HTTP_503 *down*")

    res = us.snapshot(dt.date(2026, 12, 12), boom, tmp_path / "live.json", tmp_path / "changes.csv")
    assert len(res.members) == 600 and not res.fresh
    assert "nicht ladbar" in res.warnings[0] and "_" not in res.warnings[0] and "*" not in res.warnings[0]


def test_corrupt_live_file_is_treated_as_missing(tmp_path):
    (tmp_path / "live.json").write_text("{not json", encoding="utf-8")
    assert us.read_live(tmp_path / "live.json") is None and us.sector_map(tmp_path / "live.json") == {}


def test_scan_gap_and_message_lines():
    members = {"A": "x", "B": "x", "NEWCO": "y"}
    assert us.scan_gap(members, ["A", "B", "OLDCO"]) == (["NEWCO"], ["OLDCO"])
    res = us.SnapshotResult(members, added=("NEWCO",), removed=("OLDCO",), warnings=("Quelle komisch",))
    lines = us.message_lines(res, ["A", "B", "OLDCO"])
    assert lines[0] == "⚠ Quelle komisch"
    assert any("neu NEWCO · raus OLDCO" in line for line in lines)
    assert any("im Index, nicht im Scan: NEWCO" in line and "nicht mehr im Index: OLDCO" in line for line in lines)
    assert us.message_lines(us.SnapshotResult({"A": "x"}), ["A"]) == []
    many = us.message_lines(us.SnapshotResult({f"M{i}": "" for i in range(12)}), [])
    assert "(+4)" in many[0]


def test_index_pages_point_at_member_lists() -> None:
    from src import big_universe as bu

    # "Nasdaq-100" article no longer holds the members table (0 symbols parsed on the NAS).
    assert bu.PAGES["ndx100"][0] == "List_of_NASDAQ-100_companies"
    assert bu.PAGES["sp500"][0] == "List_of_S%26P_500_companies"
