import numpy as np
import pandas as pd
import pytest

from src import zones as z


def bars(prices, end="2026-11-27", volume=1e6):
    idx = pd.bdate_range(end=end, periods=len(prices))
    p = np.asarray(prices, float)
    return pd.DataFrame({"Open": p, "High": p * 1.01, "Low": p * 0.99, "Close": p, "Volume": volume}, index=idx)


def test_move_start_is_lowest_low_in_window():
    p = np.concatenate([np.full(100, 150.0), np.linspace(120, 100, 30), np.linspace(100, 160, 120)])
    d = bars(p)
    assert d.loc[z.move_start(d), "Low"] == d["Low"].iloc[-z.MOVE_LOOKBACK_BARS:].min()


def test_compute_zones_returns_sorted_levels_with_all_names():
    p = 100 + np.cumsum(np.random.default_rng(1).normal(0.1, 1, 400))
    zs = z.compute_zones(bars(np.abs(p) + 50))
    names = {l.name for l in zs.levels}
    assert {"Jahr POC", "Seit Tief VAL", "AVWAP", "30-W-Linie"} <= names
    prices = [l.price for l in zs.levels]
    assert prices == sorted(prices)
    assert all(l.price < zs.close for l in zs.below()) and all(l.price >= zs.close for l in zs.above())


def test_avwap_weights_by_volume():
    d = bars([100, 100, 200, 200])
    d["Volume"] = [1, 1, 1000, 1000]
    assert z.anchored_vwap(d) > 190


def test_too_little_history_raises():
    with pytest.raises(ValueError):
        z.compute_zones(bars(np.full(100, 100.0)))


def test_format_zones_lists_levels():
    p = np.concatenate([np.linspace(150, 100, 150), np.linspace(100, 140, 150)])
    text = z.format_zones("X", z.compute_zones(bars(p)))
    assert "Jahr POC" in text and "AVWAP" in text


def test_no_move_profile_when_price_sits_at_the_low():
    p = np.linspace(150, 100, 300)  # still falling: the low is the last bar
    names = {l.name for l in z.compute_zones(bars(p)).levels}
    assert "AVWAP" not in names and "Seit Tief POC" not in names
