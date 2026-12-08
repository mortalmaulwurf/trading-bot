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
    # The members table moved off the "Nasdaq-100" article; it now lives on its own list page.
    "ndx100": ("List_of_NASDAQ-100_companies", 90),
}
SYMBOL_OK = re.compile(r"^[A-Z0-9]{1,6}([.\-][A-Z0-9]{1,2})?$")


class _Tables(HTMLParser):
    """Collects every table (nested ones too) as a list of rows, each a list of cell texts."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._stack: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            rows: list[list[str]] = []
            self.tables.append(rows)
            self._stack.append({"rows": rows, "row": None, "cell": None})
        elif not self._stack:
            return
        elif tag == "tr":
            self._stack[-1]["row"] = []
        elif tag in ("td", "th") and self._stack[-1]["row"] is not None:
            self._stack[-1]["cell"] = []

    def handle_endtag(self, tag):
        if not self._stack:
            return
        top = self._stack[-1]
        if tag == "table":
            self._stack.pop()
        elif tag in ("td", "th") and top["cell"] is not None and top["row"] is not None:
            text = re.sub(r"\[.*?\]", "", "".join(top["cell"])).replace("\xa0", " ")
            top["row"].append(" ".join(text.split()))
            top["cell"] = None
        elif tag == "tr" and top["row"] is not None:
            if top["row"]:
                top["rows"].append(top["row"])
            top["row"] = None

    def handle_data(self, data):
        if self._stack and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(data)


def yahoo_symbol(s: str) -> str:
    return s.strip().upper().replace(".", "-")


def parse_members(html: str) -> list[tuple[str, Optional[str]]]:
    """(symbol, GICS sector or None) from the first table with a 'Symbol' or 'Ticker' column."""
    p = _Tables()
    p.feed(html)
    for rows in p.tables:
        if not rows:
            continue
        head = [c.lower() for c in rows[0]]
        col = next((i for i, c in enumerate(head) if "symbol" in c or "ticker" in c), None)
        if col is None:
            continue
        sec = next((i for i, c in enumerate(head) if "sector" in c and "sub" not in c), None)
        out: list[tuple[str, Optional[str]]] = []
        for r in rows[1:]:
            if len(r) > col and SYMBOL_OK.match(r[col].strip().upper()):
                sector = r[sec].strip() if sec is not None and len(r) > sec else ""
                out.append((yahoo_symbol(r[col]), sector or None))
        if out:
            return out
    return []


def parse_symbols(html: str) -> list[str]:
    """Symbols from the first table whose header has a 'Symbol' or 'Ticker' column."""
    return [symbol for symbol, _ in parse_members(html)]


def fetch(title: str) -> str:
    import requests

    r = requests.get(f"https://en.wikipedia.org/api/rest_v1/page/html/{title}", timeout=30,
                     headers={"User-Agent": "trading-bot-backtest/1.0 (private research)"})
    r.raise_for_status()
    return r.text


def describe_tables(html: str) -> str:
    """Diagnostic for a failed parse: header row of the first tables."""
    p = _Tables()
    p.feed(html)
    return "; ".join(f"{len(rows)} Zeilen {rows[0][:4]}" for rows in p.tables[:6] if rows) or "keine Tabellen"


def load_big_universe(refresh: bool = False) -> list[str]:
    if CACHE.exists() and not refresh:
        return json.loads(CACHE.read_text(encoding="utf-8"))["symbols"]
    lists: dict[str, list[str]] = {}
    try:
        for key, (title, minimum) in PAGES.items():
            try:
                html = fetch(title)
                syms = parse_symbols(html)
                if len(syms) < minimum:
                    raise ValueError(f"{key}: nur {len(syms)} Symbole gefunden (erwartet ≥ {minimum}); Tabellen: {describe_tables(html)[:300]}")
                lists[key] = syms
            except Exception as exc:
                if key == "sp500":  # the main list is required, the Nasdaq 100 only adds a few names
                    raise
                print(f"Hinweis: {key} nicht ladbar, weiter ohne ({str(exc)[:200]})")
    except Exception as exc:  # network or layout change
        if MANUAL.exists():
            return sorted({yahoo_symbol(s) for s in MANUAL.read_text(encoding="utf-8").split() if s.strip()})
        raise RuntimeError(f"Konstituenten nicht ladbar ({str(exc)[:300]}). Alternative: Symbole zeilenweise in {MANUAL} legen.") from exc
    symbols = sorted(set().union(*lists.values()))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"symbols": symbols, "counts": {k: len(v) for k, v in lists.items()}}), encoding="utf-8")
    return symbols
