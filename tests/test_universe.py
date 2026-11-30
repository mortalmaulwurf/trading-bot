from collections import Counter

import yaml

from src.config import CONFIG_DIR
from src.weekly_scan import load_universe_config


def load():
    with open(CONFIG_DIR / "universe.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_universe_size_and_uniqueness():
    raw = load()
    assert len(raw["etfs"]) == 7 and len(raw["stocks"]) == 30
    symbols = [e["symbol"] for e in raw["etfs"] + raw["stocks"]]
    assert len(symbols) == len(set(symbols)) and len(load_universe_config()) == 37


def test_15_per_index_and_max_3_per_sector():
    stocks = load()["stocks"]
    for index in ("DAX", "SP500"):
        members = [s for s in stocks if s["index"] == index]
        assert len(members) == 15
        assert max(Counter(s["sector"] for s in members).values()) <= 3
