"""Indicative prices for the UI only. Never feed these into daily analysis."""

import asyncio
import math
from datetime import UTC, datetime, time, timedelta

from src.data_fetcher import fetch_intraday

from .market import SESSIONS

OPEN = {"USD": time(9, 30), "EUR": time(9)}
BAR = timedelta(minutes=5)
INTERVAL = timedelta(minutes=15)
MAX_AGE = timedelta(minutes=40)


def session(now, currency):
    zone, cutoff = SESSIONS[currency]
    local = now.astimezone(zone)
    start = local.replace(
        hour=OPEN[currency].hour, minute=OPEN[currency].minute, second=0, microsecond=0
    )
    end = (
        local.replace(hour=cutoff.hour, minute=cutoff.minute, second=0, microsecond=0)
        - INTERVAL
    )
    return start, end


def trading(now, currency):
    start, end = session(now, currency)
    return start.weekday() < 5 and start + BAR <= now < end + INTERVAL


def latest(frame, now, currency):
    """Use the end of a complete regular-session bar, not the download time."""
    if frame.empty or frame.index.tz is None or not trading(now, currency):
        return None
    start, end = session(now, currency)
    values = frame["Close"].sort_index().dropna()
    values = values[values > 0]
    values.index = values.index.tz_convert(start.tzinfo)
    values = values.between_time(start.time(), end.time(), inclusive="left")
    values = values[(values.index.minute % 5 == 0) & (values.index.second == 0)]
    values = values[values.index + BAR <= min(now, end)]
    if values.empty:
        return None
    stamp = values.index[-1].to_pydatetime() + BAR
    price = float(values.iloc[-1])
    if stamp <= start or now - stamp > MAX_AGE or not math.isfinite(price):
        return None
    previous = values.index[values.index < start]
    return price, stamp, previous[-1].date().isoformat() if len(previous) else None


def display(daily, tick, now, currency):
    """Pair a price only with its own previous trading day's official close."""
    day = daily.get("day")
    if not day:
        return None
    today = now.astimezone(SESSIONS[currency][0]).date().isoformat()
    result = {"price": daily["price"], "day": day, "asOf": None, "change": None}
    if day == today:
        if len(daily["bars"]) > 1:
            previous = daily["bars"][-2][4]
            if previous > 0:
                result["change"] = 100 * (daily["price"] / previous - 1)
    elif tick and day < today:
        price, stamp, previous_day = tick
        if stamp.date().isoformat() == today and timedelta() <= now - stamp <= MAX_AGE:
            result.update(
                price=price, day=today, asOf=stamp.isoformat(timespec="minutes")
            )
            if previous_day == day and daily["price"] > 0:
                result["change"] = 100 * (price / daily["price"] - 1)
    return result


def fetch(symbol, currency):
    try:
        frame = fetch_intraday(symbol, "5m", 7)
        return latest(frame, datetime.now(UTC), currency)
    except Exception:  # noqa: BLE001 - individual provider failures must not stop the feed
        return None


class QuoteFeed:
    """One bounded batch per market per quarter hour, shared by all clients."""

    def __init__(self):
        self.ticks = {}
        self.due = {}
        self.task = None

    def request(self, assets, now):
        if self.task and not self.task.done():
            return
        markets = {
            c for c in SESSIONS if trading(now, c) and now >= self.due.get(c, now)
        }
        if not markets:
            return
        for currency in markets:
            self.due[currency] = now + INTERVAL
        symbols = [
            (s, a["currency"]) for s, a in assets.items() if a["currency"] in markets
        ]
        self.task = asyncio.create_task(self.refresh(symbols))

    async def refresh(self, symbols):
        # Keep the web server and the hourly scanner independent of slow Yahoo responses.
        limit = asyncio.Semaphore(3)

        async def update(symbol, currency):
            async with limit:
                tick = await asyncio.to_thread(fetch, symbol, currency)
                if tick:
                    self.ticks[symbol] = tick

        await asyncio.gather(*(update(s, c) for s, c in symbols))
