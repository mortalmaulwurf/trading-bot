"""Annual company figures, requested separately from the signal scan."""

import math
import time
from datetime import date
from threading import Lock

from src.data_fetcher import fetch_annual_statements

_cache = {}
_lock = Lock()


def figures(income, cash, balance, currency, sector, today):
    def value(frame, name, period):
        if name not in frame.index or period not in frame.columns:
            return None
        try:
            n = float(frame.at[name, period])
        except (ValueError, TypeError):
            return None
        return n if math.isfinite(n) else None

    years = sorted(
        (
            p
            for p in income.columns
            if p.date() <= today
            and any(
                value(income, key, p) is not None
                for key in ("Net Income", "Total Revenue", "Operating Revenue")
            )
        ),
        reverse=True,
    )
    if not years:
        return None
    last = years[0]
    prior = next((p for p in years if 330 <= (last - p).days <= 400), None)
    revenue = (
        "Total Revenue"
        if value(income, "Total Revenue", last) is not None
        else "Operating Revenue"
    )

    def snapshot(period):
        result = {
            "day": period.date().isoformat(),
            "revenue": value(income, revenue, period),
            "profit": value(income, "Net Income", period),
        }
        if sector == "XLF":
            result["equity"] = value(balance, "Stockholders Equity", period)
        else:
            debt = value(balance, "Total Debt", period)
            liquid = value(balance, "Cash And Cash Equivalents", period)
            result["netDebt"] = (
                debt - liquid if debt is not None and liquid is not None else None
            )
            if sector != "XLRE":
                result["fcf"] = value(cash, "Free Cash Flow", period)
        return result

    return {
        "current": snapshot(last),
        "previous": snapshot(prior) if prior is not None else None,
        "operating": revenue == "Operating Revenue",
        "currency": currency
        if isinstance(currency, str) and len(currency) == 3 and currency.isalpha()
        else None,
        "stale": (today - last.date()).days > 550,
    }


def company(symbol, sector):
    # Limit concurrent downloads on the NAS. Never block the daily scan.
    with _lock:
        expiry, data = _cache.get(symbol, (0, None))
        if time.monotonic() >= expiry:
            data = figures(*fetch_annual_statements(symbol), sector, date.today())
            _cache[symbol] = (time.monotonic() + (86400 if data else 300), data)
        return data
