import numpy as np
import pandas as pd

from src import portfolio_backtest as pb
from src import weinstein_backtest as wb


def weekly(seed, n=120):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2018-01-05", periods=n, freq="W-FRI")
    c = 100 * np.exp(np.cumsum(rng.normal(0.004, 0.03, n)))
    return pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c,
                         "Volume": rng.uniform(80, 120, n)}, index=idx)


def test_prepare_accepts_strategy_and_momentum_window():
    data = {"AAA": weekly(1), "BBB": weekly(2)}
    sd, entries = pb.prepare(data, wb.without_volume, 26)
    assert set(sd) == {"AAA", "BBB"}
    assert np.isnan(sd["AAA"].momentum[:26]).all() and np.isfinite(sd["AAA"].momentum[26])
    res = pb.simulate(sd, entries, "momentum", risk=15.0, account=1500.0)
    assert all(t.shares >= 1 for t in res.trades)
