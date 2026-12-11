"""Token accounting of the assistant (decisions 175 and 176).

The counts live in their own SQLite file, <data_dir>/assistant/usage.db, not in the account database:
they are a spend counter, and the account database keeps a strict schema with backup restore.
One row per UTC day, owner (Principal.limit_id) and model; each call adds to its row.

A call in flight has a row in `reserved` (decision 232): an estimate of what it can cost, written before the
model is called and counted toward the limits. When the call ends, the row is deleted: together with the write of
the real counts, or of the estimate when the call may have been paid without an answer, or alone when it was free.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

DAY_MS = 24 * 3600 * 1000

# USD per million tokens: input, output, cache read, cache write (5 minutes). Only for the spend report.
# The refusal fallbacks (claude-sonnet-5 for Sonnet 5.5, Opus 5 and 4.8 for Opus 5.5) are here too: their
# tokens are counted under their own names. Their cache prices are estimates (decision 180).
PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-sonnet-5": (2.0, 10.0, 0.20, 2.5),
    "claude-opus-5": (5.0, 25.0, 0.50, 6.25),
    "claude-opus-4-8": (5.0, 25.0, 0.50, 6.25),
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    day TEXT NOT NULL,
    owner TEXT NOT NULL,
    model TEXT NOT NULL,
    input INTEGER NOT NULL,
    output INTEGER NOT NULL,
    cache_read INTEGER NOT NULL,
    cache_write INTEGER NOT NULL,
    PRIMARY KEY (day, owner, model)
)
"""

RESERVED = """
CREATE TABLE IF NOT EXISTS reserved (
    id INTEGER PRIMARY KEY,
    day TEXT NOT NULL,
    owner TEXT NOT NULL,
    model TEXT NOT NULL,
    input INTEGER NOT NULL,
    output INTEGER NOT NULL,
    cache_read INTEGER NOT NULL,
    cache_write INTEGER NOT NULL
)
"""

UPSERT = (
    "ON CONFLICT (day, owner, model) DO UPDATE SET "
    "input = input + excluded.input, output = output + excluded.output, "
    "cache_read = cache_read + excluded.cache_read, cache_write = cache_write + excluded.cache_write"
)
ADD = f"INSERT INTO usage VALUES (?, ?, ?, ?, ?, ?, ?) {UPSERT}"
# The WHERE keeps ON CONFLICT from being read as a join condition of the SELECT.
ADD_RESERVED = (
    "INSERT INTO usage SELECT day, owner, model, input, output, cache_read, cache_write FROM reserved "
    f"WHERE id = ? {UPSERT}"
)
# The counts of a day and every call in flight, as rows of one shape. A call that started before midnight and
# still runs counts toward the new day: its answer will be written there.
BOTH = (
    "(SELECT owner, model, input, output, cache_read, cache_write FROM usage WHERE day = ? "
    "UNION ALL SELECT owner, model, input, output, cache_read, cache_write FROM reserved)"
)


class Usage(NamedTuple):
    input: int
    output: int
    cache_read: int
    cache_write: int

    @property
    def total(self) -> int:
        """All kinds count toward the limits at full weight (decision 175)."""
        return self.input + self.output + self.cache_read + self.cache_write


def cost(model: str, usage: Usage) -> float | None:
    """Approximate cost in USD; None for a model without a price."""
    price = PRICES.get(model)
    if price is None:
        return None
    return sum(n * p for n, p in zip(usage, price, strict=True)) / 1e6


class UsageStore:
    """Daily token counts. clock() is milliseconds; tests replace it."""

    def __init__(self, path: Path, clock: Callable[[], int]) -> None:
        self.path = path
        self.clock = clock
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._db() as conn:
            conn.execute(SCHEMA)
            conn.execute(RESERVED)
        os.chmod(path, 0o600)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def day(self, offset: int = 0) -> str:
        return datetime.fromtimestamp((self.clock() + offset * DAY_MS) / 1000, UTC).strftime("%Y-%m-%d")

    def add(self, owner: str, model: str, usage: Usage) -> None:
        with self._db() as conn:
            conn.execute(ADD, (self.day(), owner, model, *usage))

    def reserve(self, owner: str, model: str, estimate: Usage) -> int:
        """Writes the estimate of a call that is about to start; returns its id for `settle`."""
        with self._db() as conn:
            cursor = conn.execute(
                "INSERT INTO reserved (day, owner, model, input, output, cache_read, cache_write) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.day(), owner, model, *estimate),
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid

    def settle(self, reservation: int, owner: str, spent: Iterable[tuple[str, Usage]] | None) -> None:
        """Ends a call in flight in one transaction: the reservation goes, the counts `spent` are added.

        `spent` is the real counts by model; an empty one for a call that cost nothing; None for a call that may have
        been paid without an answer: then the estimate itself is counted, on the day it was reserved.
        """
        with self._db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if spent is None:
                    conn.execute(ADD_RESERVED, (reservation,))
                else:
                    for model, usage in spent:
                        conn.execute(ADD, (self.day(), owner, model, *usage))
                conn.execute("DELETE FROM reserved WHERE id = ?", (reservation,))
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:  # SQLite has already rolled back after some errors (a full disk)
                    conn.execute("ROLLBACK")
                raise

    def count_stale(self) -> int:
        """Counts the estimates of the calls a stopped server left in flight: whether they were paid is not known.

        The server calls it once at start; the report tool does not.
        """
        with self._db() as conn:
            ids = [int(row[0]) for row in conn.execute("SELECT id FROM reserved")]
        for reservation in ids:
            self.settle(reservation, "", None)
        return len(ids)

    def _sum(self, owner: str | None) -> int:
        where, args = ("WHERE owner = ?", (owner,)) if owner else ("", ())
        with self._db() as conn:
            row = conn.execute(
                f"SELECT COALESCE(SUM(input + output + cache_read + cache_write), 0) FROM {BOTH} {where}",
                (self.day(), *args),
            ).fetchone()
        return int(row[0])

    def tokens_today(self, owner: str) -> int:
        return self._sum(owner)

    def tokens_today_total(self) -> int:
        return self._sum(None)

    def dollars_today(self, owner: str | None = None) -> float:
        """Today's cost in USD of one owner, or of the server with None (the lab's limits, decision 216).

        A model without a price counts at the highest price of the table, so that the limit is not skipped.
        """
        where, args = ("WHERE owner = ?", (owner,)) if owner else ("", ())
        with self._db() as conn:
            rows = conn.execute(
                f"SELECT model, SUM(input), SUM(output), SUM(cache_read), SUM(cache_write) FROM {BOTH} "
                f"{where} GROUP BY model",
                (self.day(), *args),
            ).fetchall()
        top = max(PRICES.values(), key=lambda p: p[1])
        total = 0.0
        for row in rows:
            usage = Usage(*(int(n) for n in row[1:]))
            price = cost(row[0], usage)
            total += price if price is not None else sum(n * p for n, p in zip(usage, top, strict=True)) / 1e6
        return total

    def report(self, days: int) -> list[dict[str, Any]]:
        """Rows of the last `days` UTC days, today included, by day, owner and model."""
        with self._db() as conn:
            rows = conn.execute(
                "SELECT * FROM usage WHERE day >= ? ORDER BY day, owner, model", (self.day(1 - days),)
            ).fetchall()
        return [
            {
                "day": r["day"],
                "owner": r["owner"],
                "model": r["model"],
                "input": r["input"],
                "output": r["output"],
                "cacheRead": r["cache_read"],
                "cacheWrite": r["cache_write"],
            }
            for r in rows
        ]
