"""One shared journal. A revision protects edits made from older browser tabs."""

import hashlib
import json
from collections import Counter
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Trade(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    symbol: str = Field(pattern=r"^[A-Za-z0-9.^=-]{1,32}$")
    day: date
    sold: date | None = None
    qty: int = Field(strict=True, gt=0, le=100_000_000)
    entry: float = Field(gt=0, le=1e9)
    exit: float | None = Field(ge=0, le=1e9)
    cost: float = Field(ge=0, le=1e9)
    note: str = Field(max_length=400)

    @model_validator(mode="after")
    def check_sale(self):
        if self.sold and (self.exit is None or self.sold < self.day):
            raise ValueError("Ungültiges Verkaufsdatum")
        return self


class Change(BaseModel):
    revision: int = Field(ge=0)
    action: Literal["save", "migrate", "import"]
    trades: list[Trade] = Field(max_length=10000)


def initialize(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS journal(
            id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, trades TEXT NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO journal VALUES(1,0,'[]')")
        db.execute("""CREATE TABLE IF NOT EXISTS journal_imports(
            fingerprint TEXT PRIMARY KEY, copies INTEGER NOT NULL)""")


def read(db):
    revision, raw = db.execute(
        "SELECT revision, trades FROM journal WHERE id=1"
    ).fetchone()
    return {"revision": revision, "trades": json.loads(raw)}


def fingerprint(trade):
    return hashlib.sha256(json.dumps(trade, sort_keys=True).encode()).hexdigest()


def write(db, change):
    trades = [t.model_dump(mode="json", exclude_defaults=True) for t in change.trades]
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = read(db)
        if current["revision"] != change.revision:
            return None
        if change.action != "save":
            # Preserve identical purchases in one backup without duplicating them
            # when two devices hold the same old journal.
            existing = Counter(map(fingerprint, current["trades"]))
            if change.action == "migrate":
                existing |= Counter(
                    dict(db.execute("SELECT fingerprint, copies FROM journal_imports"))
                )
            seen = Counter()
            additions = []
            for trade in trades:
                key = fingerprint(trade)
                seen[key] += 1
                if seen[key] > existing[key]:
                    additions.append(trade)
            if change.action == "migrate":
                db.executemany(
                    """INSERT INTO journal_imports VALUES(?,?)
                    ON CONFLICT(fingerprint) DO UPDATE SET copies=max(copies,excluded.copies)""",
                    seen.items(),
                )
            trades = additions + current["trades"]
        if len(trades) > 10000:
            raise ValueError("Journal voll")
        if trades == current["trades"]:
            return current
        db.execute(
            "UPDATE journal SET revision=revision+1, trades=? WHERE id=1",
            (json.dumps(trades),),
        )
        return read(db)
