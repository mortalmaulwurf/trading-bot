"""Dip rule (unchanged) on the large universe, plus an earnings-proxy filter. Per-trade test.

Question: is the dip rule's weak result on 37 stocks (OOS avg R +0.14, PF 1.16) a small-universe effect?
Hypotheses, fixed BEFORE the run (rules of src/dip_scan.py unchanged, plan exit, costs 0.1 % per side):
  A  plain dip rule on the large universe.
  C  same, but no entry when a report is expected within the next 7 days. Report dates come from the price data
     itself (no look-ahead): an "event" is a day with a gap of >= 3 % at the open and volume >= 2.5x the 50-day
     average; reports are expected 91, 182, 273 and 364 days after every earlier event.
Decision rule (OOS = entries from 2022): avg R >= +0.25, bootstrap interval above 0 and n >= 500 -> "trägt".
C only counts as better if it also beats A by >= +0.05 R. F3 on the same stocks is printed as reference.
Per symbol results are cached in data/dip_big/ (resumable). Default: every 2nd stock of the S&P 500 list (~250);
`--all` adds the rest. Takes long (zones are computed per signal day): start it and keep the SSH session open.
Usage: python -m src.dip_big_backtest [--all]
"""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from . import backtest as bt
from . import big_backtest as bb
from . import dip_backtest as db
from . import dip_scan as dip
from . import market_data as md
from .weekly_scan import DEFAULT_BENCHMARK, benchmark_for

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "dip_big"
VERSION = "v1"
EVENT_GAP = 0.03
EVENT_VOLUME = 2.5
EVENT_AVG_DAYS = 50
REPORT_STEP_DAYS = 91
WARN_DAYS = 7
MIN_AVG_R = 0.25
MIN_OOS_TRADES = 500
MIN_FILTER_GAIN = 0.05

_DATA: dict[str, pd.DataFrame] = {}  # filled before the worker pool forks


def events(df: pd.DataFrame) -> pd.DatetimeIndex:
    gap = (df["Open"] / df["Close"].shift(1) - 1).abs()
    vol = df["Volume"] / df["Volume"].shift(1).rolling(EVENT_AVG_DAYS).mean()
    return df.index[((gap >= EVENT_GAP) & (vol >= EVENT_VOLUME)).fillna(False).to_numpy()]


def earnings_block(df: pd.DataFrame, ev: pd.DatetimeIndex) -> np.ndarray:
    """True on days when a report is expected within the next WARN_DAYS, using only events before that day."""
    dates = df.index.values
    block = np.zeros(len(df), dtype=bool)
    for e in ev:
        for k in range(1, 5):
            hi = e + pd.Timedelta(days=REPORT_STEP_DAYS * k)
            lo = hi - pd.Timedelta(days=WARN_DAYS)
            block |= (dates >= np.datetime64(lo)) & (dates <= np.datetime64(hi))
    return block


def _pack(trades: list[bt.Trade]) -> list[list]:
    return [[t.symbol, str(t.entry_date.date()), str(t.exit_date.date()), t.entry, t.exit, t.stop, t.r] for t in trades]


def _unpack(rows: list[list]) -> list[bt.Trade]:
    return [bt.Trade(r[0], pd.Timestamp(r[1]), pd.Timestamp(r[2]), r[3], r[4], r[5], r[6]) for r in rows]


def spans_event(trades: list[bt.Trade], ev: pd.DatetimeIndex) -> list[bool]:
    """Diagnostic only (uses the future): does the holding period contain an event day?"""
    return [bool(((ev > t.entry_date) & (ev <= t.exit_date)).any()) for t in trades]


def work(symbol: str) -> tuple[str, dict]:
    path = CACHE_DIR / f"{symbol}.json"
    if path.exists():
        cached = json.loads(path.read_text(encoding="utf-8"))
        if cached.get("version") == VERSION:
            return symbol, cached
    df, bench = _DATA[symbol], _DATA[benchmark_for(symbol)]
    ev = events(df)
    block = earnings_block(df, ev)
    sig: dict = {}
    a = db.simulate_dip(symbol, df, bench, signal_cache=sig)
    a2 = db.simulate_dip(symbol, df, bench, cost=2 * bt.COST_PER_SIDE, signal_cache=sig)
    c = db.simulate_dip(symbol, df, bench, entry_block=block, signal_cache=sig)
    res = {"version": VERSION, "a": _pack(a), "a2": _pack(a2), "c": _pack(c), "span": spans_event(a, ev), "events": len(ev)}
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res), encoding="utf-8")
    return symbol, res


def decide(oos: bt.Stats, ci_low: float, gain: Optional[float] = None) -> str:
    ok = oos.n >= MIN_OOS_TRADES and oos.avg_r >= MIN_AVG_R and ci_low > 0
    if gain is not None:
        ok = ok and gain >= MIN_FILTER_GAIN
    return "trägt" if ok else "trägt nicht"


def main(argv: Optional[list[str]] = None) -> int:
    from .big_universe import load_big_universe

    args = sys.argv[1:] if argv is None else argv
    symbols = load_big_universe()
    if "--all" not in args:
        symbols = symbols[::2]
    data, _ = md.load_universe(symbols + [DEFAULT_BENCHMARK], years=12)
    _DATA.update(data)
    todo = [s for s in symbols if s in data and len(data[s]) > db.MIN_HISTORY and s != DEFAULT_BENCHMARK]
    print(f"Dip-Regel auf {len(todo)} Werten (Standard: jeder zweite der S&P-500-Liste). Das dauert lange, "
          f"Zwischenstände liegen in data/dip_big/ und werden bei einem neuen Start übernommen.", flush=True)

    results: dict[str, dict] = {}
    start = time.time()
    with mp.get_context("fork").Pool(2) as pool:
        for k, (sym, res) in enumerate(pool.imap_unordered(work, todo), 1):
            results[sym] = res
            if k % 10 == 0 or k == len(todo):
                el = time.time() - start
                print(f"  {k}/{len(todo)} Werte fertig, {el / 60:.0f} min, Rest ca. {el / k * (len(todo) - k) / 60:.0f} min", flush=True)

    def collect(key: str) -> list[bt.Trade]:
        return sorted((t for r in results.values() for t in _unpack(r[key])), key=lambda t: t.entry_date)

    a, a2, c = collect("a"), collect("a2"), collect("c")
    f3 = bt.run_universe({s: data[s] for s in todo}, bt.f3)
    print()
    for label, sample in (("A  Dip-Regel unverändert", a), ("C  Dip-Regel ohne Einstieg vor Zahlen", c), ("F3 auf denselben Werten (Messlatte)", f3)):
        is_t, oos_t = bt.split_is_oos(sample)
        print(f"{label}:")
        print(bb._line("gesamt", bt.stats(sample)))
        print(bb._line("IS bis 2021", bt.stats(is_t)))
        print(bb._line("OOS ab 2022", bt.stats(oos_t)))
    print("\nJe Einstiegsjahr (A):")
    for y, s in bb.by_year(a).items():
        print(f"  {y}: n={s.n:>4} · Ø R {s.avg_r:+.2f} · PF {s.profit_factor:.2f}")
    flags = [f for sym in sorted(results) for f in results[sym]["span"]]
    ordered = [t for sym in sorted(results) for t in _unpack(results[sym]["a"])]
    r_span = [t.r for t, f in zip(ordered, flags) if f]
    r_free = [t.r for t, f in zip(ordered, flags) if not f]
    if r_span and r_free:
        print(f"\nDiagnose (nutzt die Zukunft, nur zur Einordnung): Trades über einen Zahlentag hinweg {len(r_span)} "
              f"({len(r_span) / len(ordered):.0%}), Ø R {np.mean(r_span):+.2f}; übrige {len(r_free)}, Ø R {np.mean(r_free):+.2f}")
    oos_a, oos_c = bt.split_is_oos(a)[1], bt.split_is_oos(c)[1]
    sa, sc, s2 = bt.stats(oos_a), bt.stats(oos_c), bt.stats(bt.split_is_oos(a2)[1])
    lo_a, hi_a = bb.bootstrap_ci(oos_a)
    lo_c, hi_c = bb.bootstrap_ci(oos_c)
    print(f"\nOOS A bei doppelten Kosten: Ø R {s2.avg_r:+.2f} · PF {s2.profit_factor:.2f}")
    print(f"OOS A: Ø R {sa.avg_r:+.2f}, 95 %-Intervall {lo_a:+.2f} bis {hi_a:+.2f}, n={sa.n} → Dip-Regel {decide(sa, lo_a)}")
    print(f"OOS C: Ø R {sc.avg_r:+.2f}, 95 %-Intervall {lo_c:+.2f} bis {hi_c:+.2f}, n={sc.n} → Filter {decide(sc, lo_c, sc.avg_r - sa.avg_r)}")
    print(f"\nEntscheidungsregel vorab: Ø R ≥ +{MIN_AVG_R:.2f}, Intervall > 0, n ≥ {MIN_OOS_TRADES}; Filter zusätzlich ≥ +{MIN_FILTER_GAIN:.2f} R besser als A.")
    print("Hinweis: Zahlentermine aus Kurslücken geschätzt, aktuelle Konstituenten (Survivorship Bias), bereinigte Kurse, "
          "kein Positionslimit, nur geschlossene Trades.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
