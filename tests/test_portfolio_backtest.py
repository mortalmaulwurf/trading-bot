import numpy as np
import pandas as pd

from src import portfolio_backtest as pb

IDX = pd.bdate_range("2024-01-01", periods=12)


def sym(entry_days=(), stop=95.0, price=100.0, exit_days=(), lows=None, opens=None, momentum=0.0, fx=1.0):
    n = len(IDX)
    o = np.full(n, price, float) if opens is None else np.array(opens, float)
    l = np.full(n, price - 1.0) if lows is None else np.array(lows, float)
    e = np.zeros(n, bool); e[list(entry_days)] = True
    x = np.zeros(n, bool); x[list(exit_days)] = True
    return pb.SymData(IDX, o, l, e, np.full(n, stop), x, np.full(n, momentum), fx, {t: i for i, t in enumerate(IDX)})


def entries_of(sd):
    out = {}
    for name, d in sd.items():
        for i in range(1, len(IDX)):
            if d.entry_sig[i - 1]:
                out.setdefault(IDX[i], []).append((name, i))
    return out


def run(sd, **kw):
    return pb.simulate(sd, entries_of(sd), **kw)


def test_slot_limit_takes_highest_momentum_and_counts_missed():
    sd = {n: sym([2], momentum=m) for n, m in (("A", 0.1), ("B", 0.5), ("C", 0.3))}
    res = run(sd, max_pos=1)
    assert res.missed["Plätze voll"] == 2
    assert res.trades == []                                          # still open at the end, not counted
    res2 = run({**sd, "B": sym([2], momentum=0.5, exit_days=[4], opens=[100] * 4 + [110] * 8)}, max_pos=1)
    assert [t.symbol for t in res2.trades] == ["B"]


def test_random_rule_depends_on_seed_but_is_reproducible():
    base = {n: sym([2], exit_days=[4], opens=[100] * 4 + [110] * 8) for n in "ABCDEF"}
    pick = lambda seed: run(base, rule="random", max_pos=1, seed=seed).trades[0].symbol  # noqa: E731
    assert pick(1) == pick(1) and len({pick(s) for s in range(12)}) > 1


def test_pnl_costs_and_r():
    d = sym([2], exit_days=[4], opens=[100] * 4 + [110] * 8)         # buy 100, stop 95, sell 110: 3 shares
    t = run({"A": d}, cost_pct=0.001, fixed=1.0).trades[0]
    assert t.shares == 3 and abs(t.pnl_eur - (30 - 0.001 * 3 * 210 - 2)) < 1e-9
    assert abs(t.r - t.pnl_eur / 15) < 1e-9
    assert abs(run({"A": d}, cost_pct=0.0).trades[0].pnl_eur - 30) < 1e-9


def test_untradable_and_too_large_are_skipped():
    assert run({"A": sym([2], stop=60.0)}).missed["nicht handelbar (kein ganzes Stück)"] == 1   # 40 per share > 15
    big = run({"A": sym([2], stop=99.9)})                              # 150 shares = 15000 EUR > 500
    assert big.missed["zu groß (> 500 EUR)"] == 1 and big.trades == []


def test_stop_gap_and_entry_day_stop():
    gap = sym([2], opens=[100] * 4 + [80] * 8)                         # gap through the stop: sold at the open
    assert run({"A": gap}).trades[0].pnl_eur < -15
    lows = [99.0] * 12; lows[3] = 90.0                                 # touches the stop on the entry day
    t = run({"A": sym([2], lows=lows)}).trades[0]
    assert t.entry_date == t.exit_date and abs(t.r + 1) < 0.1


def test_exit_and_entry_on_the_same_open_share_one_slot():
    sd = {"A": sym([2], exit_days=[5], opens=[100] * 6 + [105] * 6), "B": sym([5], exit_days=[7], opens=[100] * 6 + [104] * 6)}
    res = run(sd, max_pos=1)
    assert [t.symbol for t in res.trades] == ["A", "B"] and res.missed["Plätze voll"] == 0


def test_summary_drawdown_and_verdict_keys():
    t = lambda i, pnl: pb.PTrade("X", IDX[i], IDX[i + 1], 1, pnl, pnl / 15)  # noqa: E731
    s = pb.summarize([t(0, 20), t(2, -15), t(4, -10), t(6, 30)])
    assert s.n == 4 and s.total == 25 and s.max_dd == 25 and abs(s.pf - 50 / 25) < 1e-9
    assert pb.summarize([]).n == 0
    assert set(pb.verdict([t(0, 5)] * 40, [t(0, 4)] * 40)) == {
        "min_30_trades", "pf_1_3_and_1_2_at_double_cost", "is_oos_positive_oos_half_of_is", "positive_without_best_trade"}


def test_prepare_and_random_runs_on_synthetic_data():
    r = np.random.default_rng(3)
    data = {}
    for k, name in enumerate(("A", "B.DE")):
        p = 50 * np.exp(np.cumsum(r.normal(0.0008, 0.012, 1500)))
        idx = pd.bdate_range(end="2026-12-01", periods=1500)
        data[name] = pd.DataFrame({"Open": p, "High": p * 1.01, "Low": p * 0.99, "Close": p, "Volume": 1e6}, index=idx)
    sd, entries = pb.prepare(data)
    assert entries and all(v for v in entries.values())
    runs = pb.random_runs(sd, entries, runs=3, fixed=1.0)
    assert len(runs) == 3
    ok, text = pb.selection_verdict(pb.simulate(sd, entries, "momentum", fixed=1.0).trades, runs)
    assert isinstance(ok, bool) and "Perzentil" in text


def test_fee_free_from_volume_and_account_scaling():
    d = sym([2], exit_days=[4], opens=[100] * 4 + [110] * 8)          # 3 shares = 300 EUR per order
    paid = run({"A": d}, cost_pct=0.0, fixed=1.0).trades[0]
    free = run({"A": d}, cost_pct=0.0, fixed=1.0, free_from=250.0).trades[0]
    assert abs(paid.pnl_eur - 28) < 1e-9 and abs(free.pnl_eur - 30) < 1e-9
    big = run({"A": d}, cost_pct=0.0, risk=150.0, account=15000.0).trades[0]   # 30 shares, 3000 EUR, cap 5000
    assert big.shares == 30 and abs(big.pnl_eur - 300) < 1e-9


def test_main_accepts_account_and_risk_arguments(monkeypatch, capsys):
    from src import market_data as md
    from src import weekly_scan

    r = np.random.default_rng(5)
    idx = pd.bdate_range(end="2026-12-01", periods=1500)
    p = 50 * np.exp(np.cumsum(r.normal(0.0008, 0.012, 1500)))
    frame = pd.DataFrame({"Open": p, "High": p * 1.01, "Low": p * 0.99, "Close": p, "Volume": 1e6}, index=idx)
    monkeypatch.setattr(md, "load_universe", lambda syms, **k: ({s: frame for s in syms}, []))
    monkeypatch.setattr(weekly_scan, "load_universe_config", lambda *a, **k: {"A.DE": "A"})
    monkeypatch.setattr(pb, "RANDOM_RUNS", 2)
    assert pb.main(["5000", "50"]) == 0
    out = capsys.readouterr().out
    assert "50 € Risiko" in out and "Konto 5000 €" in out and "Variante C" in out and "Verlustgrenze 500 €" in out
