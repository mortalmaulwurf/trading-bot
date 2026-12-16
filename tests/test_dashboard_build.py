import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.dashboard import market_data
from src.dashboard.build import build_dataset, write_site
from src.dashboard.demo_data import synthetic_daily
from src.dashboard.universe import load_universe

NOW = dt.datetime(2026, 12, 16, 23, 0, tzinfo=dt.timezone.utc)


class UniverseTest(unittest.TestCase):
    def test_config_is_consistent(self):
        u = load_universe()
        symbols = [a.symbol for a in u.assets]
        self.assertEqual(len(symbols), len(set(symbols)))
        etfs = {a.symbol for a in u.assets if a.kind == "etf"}
        self.assertEqual(len(etfs), 11)
        self.assertTrue(all(a.sector in etfs for a in u.assets if a.kind == "stock"))
        self.assertIn(u.benchmark, symbols)


class BuildTest(unittest.TestCase):
    def test_dataset_is_valid_json_and_complete(self):
        u = load_universe()
        frames = {a.symbol: synthetic_daily(a.symbol) for a in u.assets}
        data = build_dataset(u, frames, {}, [], now=NOW, demo=True)
        text = json.dumps(data, allow_nan=False)           # fails on NaN / Infinity
        self.assertEqual(len(data["assets"]), len(u.assets))
        self.assertEqual(len(data["sectors"]), 11)
        first = data["assets"][0]
        self.assertEqual(len(first["tf"]["1d"]["candles"]), 130)
        self.assertIn(first["tf"]["1d"]["status"], (0, 1, 2, 3))
        self.assertIn("rotation", json.loads(text))

    def test_asset_with_too_little_data_is_reported_not_fatal(self):
        u = load_universe()
        frames = {a.symbol: synthetic_daily(a.symbol) for a in u.assets}
        frames["AAPL"] = frames["AAPL"].iloc[-60:]
        errors: dict[str, str] = {}
        data = build_dataset(u, frames, errors, [], now=NOW)
        self.assertIn("AAPL", errors)
        self.assertNotIn("AAPL", [a["symbol"] for a in data["assets"]])

    def test_write_site_creates_all_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_site({"assets": []}, Path(tmp))
            for name in ("index.html", "app.js", "style.css", "data.json"):
                self.assertTrue((Path(tmp) / name).exists())
            self.assertEqual(json.loads(path.read_text()), {"assets": []})


class MarketDataTest(unittest.TestCase):
    def test_stale_cache_is_used_when_download_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            ok = market_data.fetch_all(["X"], cache_dir=cache, download=lambda s, d: synthetic_daily(s, 50))
            self.assertEqual(ok.errors, {})

            def boom(symbol, days):
                raise ConnectionError("offline")

            res = market_data.fetch_all(["X"], cache_dir=cache, max_age_hours=0, download=boom)
            self.assertIn("X", res.errors)
            self.assertEqual(res.stale, ["X"])
            self.assertEqual(len(res.frames["X"]), 50)

    def test_symbol_without_cache_and_download_is_error_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = market_data.fetch_all(["Y"], cache_dir=Path(tmp), download=lambda s, d: pd.DataFrame())
            self.assertIn("Y", res.errors)
            self.assertNotIn("Y", res.frames)

    def test_unfinished_bars_are_dropped(self):
        df = synthetic_daily("Z", 30, end="2026-12-16")
        early = dt.datetime(2026, 12, 16, 15, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(len(market_data.drop_unfinished_bar(df, early)), 29)
        self.assertEqual(len(market_data.drop_unfinished_bar(df, NOW)), 30)

    def test_weekly_drops_running_week(self):
        df = synthetic_daily("Z", 30, end="2026-12-16")   # Wednesday
        weekly = market_data.to_weekly(df, NOW)
        self.assertLessEqual(weekly.index[-1].date(), dt.date(2026, 12, 11))
        friday_close = dt.datetime(2026, 12, 18, 23, 0, tzinfo=dt.timezone.utc)
        full = synthetic_daily("Z", 30, end="2026-12-18")
        self.assertEqual(market_data.to_weekly(full, friday_close).index[-1].date(), dt.date(2026, 12, 18))


if __name__ == "__main__":
    unittest.main()
