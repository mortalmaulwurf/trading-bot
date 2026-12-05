"""Large test universe: S&P 500 plus Nasdaq 100 constituents, read from Wikipedia at run time.

The lists are the CURRENT constituents (survivorship bias stays). Fetched once and cached in
data/universe_big.json. If Wikipedia cannot be reached and no cache exists, put one Yahoo symbol
per line into data/universe_big.txt.
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CACHE = DATA_DIR / "universe_big.json"
MANUAL = DATA_DIR / "universe_big.txt"
PAGES = {
    "sp500": ("List_of_S%26P_500_companies", 400),
    "ndx100": ("Nasdaq-100", 90),
}
SYMBOL_OK = re.compile(r"^[A-Z0-9]{1,6}([.\-][A-Z0-9]{1,2})?$")


class _Tables(HTMLParser):
    """Collects every table as a list of rows, each a list of cell texts."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._depth = 0
        self._row: Optional[list[str]] = None
        self._cell: Optional[list[str]] = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._depth += 1
            if self._depth == 1:
                self.tables.append([])
        elif self._depth == 1 and tag == "tr":
            self._row = []
        elif self._depth == 1 and tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag == "table":
            self._depth = max(0, self._depth - 1)
        elif self._depth == 1 and tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\[.*?\]", "", "".join(self._cell)).strip())
            self._cell = None
        elif self._depth == 1 and tag == "tr" and self._row is not None:
            if self._row:
                self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def yahoo_symbol(s: str) -> str:
    return s.strip().upper().replace(".", "-")


def parse_symbols(html: str) -> list[str]:
    """Symbols from the first table whose header has a 'Symbol' or 'Ticker' column."""
    p = _Tables()
    p.feed(html)
    for rows in p.tables:
        if not rows:
            continue
        head = [c.lower() for c in rows[0]]
        col = next((i for i, c in enumerate(head) if c in ("symbol", "ticker")), None)
        if col is None:
            continue
        out = [r[col].strip().upper() for r in rows[1:] if len(r) > col and SYMBOL_OK.match(r[col].strip().upper())]
        if out:
            return [yahoo_symbol(s) for s in out]
    return []


def fetch(title: str) -> str:
    import requests

    r = requests.get(f"https://en.wikipedia.org/api/rest_v1/page/html/{title}", timeout=30,
                     headers={"User-Agent": "trading-bot-backtest/1.0 (private research)"})
    r.raise_for_status()
    return r.text


def load_big_universe(refresh: bool = False) -> list[str]:
    if CACHE.exists() and not refresh:
        return json.loads(CACHE.read_text(encoding="utf-8"))["symbols"]
    try:
        lists = {}
        for key, (title, minimum) in PAGES.items():
            syms = parse_symbols(fetch(title))
            if len(syms) < minimum:
                raise ValueError(f"{key}: nur {len(syms)} Symbole gefunden (erwartet ≥ {minimum})")
            lists[key] = syms
    except Exception as exc:  # network or layout change
        if MANUAL.exists():
            return sorted({yahoo_symbol(s) for s in MANUAL.read_text(encoding="utf-8").split() if s.strip()})
        raise RuntimeError(f"Konstituenten nicht ladbar ({exc}). Alternative: Symbole zeilenweise in {MANUAL} legen.") from exc
    symbols = sorted(set().union(*lists.values()))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"symbols": symbols, "counts": {k: len(v) for k, v in lists.items()}}), encoding="utf-8")
    return symbols
