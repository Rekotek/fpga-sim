"""The queue of jobs and the reading of their results (spec section 8.1).

Foreign code runs only inside one-shot containers; launcher.py starts them.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import Settings
from .launcher import Finished, make_launcher


class Busy(Exception):
    """The job queue did not free up in the allotted time."""


class TooMany(Exception):
    """The owner already has as many jobs running and waiting as one owner may have."""


class FairSlots:
    """Job slots with a fair queue (decisions 165, 228).

    A free slot is taken at once. A freed slot goes first to an owner who has no jobs running now, then to one
    who has; in each group, to the owner who got a slot longest ago (one who has no job running or waiting counts
    as never served and goes first), and among equals to whoever queued earlier. On an idle server one owner
    takes all the slots, but does not hold them while other owners wait, and owners that keep a backlog get
    slots in turn with the others. One owner has at most per_owner jobs running and waiting (0: no limit), one guest at
    most per_guest (decision 234). The owner is the key or the account, as with the per-minute limits (decision 121).

    A long job is one that may run longer than the queue wait (a testbench). One owner runs at most
    long_per_owner of them at a time (0: no limit); the next one waits, also while a slot is free, and gives
    way: a freed slot goes to the waiters that may run, a guest among them. So one owner does not hold every
    slot for longer than the others wait.
    """

    def __init__(
        self,
        capacity: int,
        guests_at_once: int = 0,
        guests_waiting: int = 0,
        per_owner: int = 0,
        long_per_owner: int = 0,
        per_guest: int = 0,
    ) -> None:
        self.capacity = capacity
        # Guests (decision 220, owners "guest:…"): at most guests_at_once run, at most guests_waiting wait, and a
        # freed slot goes to a guest only when no account waits.
        self.guests_at_once = guests_at_once
        self.guests_waiting = guests_waiting
        self.per_owner = per_owner
        self.per_guest = per_guest
        self.long_per_owner = long_per_owner
        self.running: dict[str, int] = {}
        self._long: dict[str, int] = {}  # long jobs running, by owner
        self._busy = 0
        self._guests = 0  # guest jobs running
        self._waiting: list[tuple[str, asyncio.Future[None], bool]] = []  # owner, the slot, a long job
        # Jobs of an owner, running and waiting, and the turn in which the owner last got a slot. Both are kept
        # only while the owner has a job: the tables do not grow with the owners seen.
        self._held: dict[str, int] = {}
        self._served: dict[str, int] = {}
        self._turn = 0
        self.waited = 0  # jobs that entered the queue

    def full(self) -> bool:
        return self._busy >= self.capacity

    def _may_run(self, owner: str, long: bool) -> bool:
        """The limits of the owner's class and of long jobs let the job take a slot when one is free."""
        if is_guest(owner) and self._guests >= self.guests_at_once:
            return False
        return not (long and self.long_per_owner and self._long.get(owner, 0) >= self.long_per_owner)

    async def acquire(self, owner: str, timeout: float, long: bool = False) -> None:
        """A slot for the owner's job; TimeoutError if no slot came within timeout seconds.

        Busy at once for a guest when guests_waiting guests already wait; TooMany at once for an owner
        who has per_owner jobs running and waiting, and for a guest who has per_guest.
        """
        limit = self.per_guest if is_guest(owner) and self.per_guest else self.per_owner
        if limit and self._held.get(owner, 0) >= limit:
            raise TooMany
        # A free slot with a waiter that may run does not happen: release hands it over at once. A guest may
        # wait while a slot is free (guests_at_once guests already run), and so may a long job of an owner
        # whose long job runs.
        if not self.full() and self._may_run(owner, long):
            self._held[owner] = self._held.get(owner, 0) + 1
            self._take(owner, long)
            return
        if is_guest(owner) and sum(is_guest(o) for o, _, _ in self._waiting) >= self.guests_waiting:
            raise Busy
        self._held[owner] = self._held.get(owner, 0) + 1
        entry = (owner, asyncio.get_running_loop().create_future(), long)
        self._waiting.append(entry)
        self.waited += 1
        try:
            await asyncio.wait_for(asyncio.shield(entry[1]), timeout)
        except BaseException:
            if entry[1].done():
                # The slot was given at the same moment the wait ended: it is returned.
                self.release(owner, long)
            else:
                self._waiting.remove(entry)
                self._drop(owner)
            raise

    def release(self, owner: str, long: bool = False) -> None:
        self._busy -= 1
        if is_guest(owner):
            self._guests -= 1
        if long:
            self._long[owner] -= 1
            if not self._long[owner]:
                del self._long[owner]
        left = self.running[owner] - 1
        if left:
            self.running[owner] = left
        else:
            del self.running[owner]
        while self._waiting and not self.full():
            # Of the waiters that may run: accounts before guests (spec section 8.5); in each, owners without
            # running jobs first, then the turn of the last slot.
            order = [i for i, (o, _, lng) in enumerate(self._waiting) if self._may_run(o, lng)]
            if not order:
                break
            index = min(order, key=lambda i: self._rank(self._waiting[i][0]))  # min keeps the queue order in a tie
            waiter, future, waiter_long = self._waiting.pop(index)
            self._take(waiter, waiter_long)
            future.set_result(None)
        # After the handover: the owner who released counts as served until then, and does not pass as a new one.
        self._drop(owner)

    def _rank(self, owner: str) -> tuple[bool, bool, int]:
        return (is_guest(owner), owner in self.running, self._served.get(owner, 0))

    def _take(self, owner: str, long: bool) -> None:
        self._busy += 1
        if is_guest(owner):
            self._guests += 1
        if long:
            self._long[owner] = self._long.get(owner, 0) + 1
        self.running[owner] = self.running.get(owner, 0) + 1
        self._turn += 1
        self._served[owner] = self._turn

    def _drop(self, owner: str) -> None:
        """One job of the owner is over (ran, or left the queue without a slot)."""
        left = self._held[owner] - 1
        if left:
            self._held[owner] = left
        else:
            del self._held[owner]
            self._served.pop(owner, None)


def is_guest(owner: str) -> bool:
    """A guest's job (decision 220): its owner is Principal.limit_id "guest:<address hash>"."""
    return owner.startswith("guest:")


@dataclass
class JobOutcome:
    # ok, verilator_failed, c_code, toolchain_failed, oom, too_large, timeout, disk; a testbench also has compile_failed
    status: str
    result: dict[str, Any]
    out_dir: Path  # /work/out of the job; exists while the context is open
    wall_ms: float
    waited_ms: float


@dataclass
class JobStats:
    started: int = 0
    running: int = 0
    max_running: int = 0
    queued: int = 0  # jobs that had to wait in the queue


def read_outcome(done: Finished) -> tuple[str, dict[str, Any]]:
    """State and result of a job by how its container ended. What the job wrote is untrusted data."""
    if done.over_disk:
        return "disk", {}
    if done.timed_out:
        return "timeout", {}
    if done.result_error is not None:
        return "toolchain_failed", {"log": f"итог задания не читается: {done.result_error}"}
    if done.result is not None:
        try:
            result = json.loads(done.result.decode("utf-8"))
            if not isinstance(result, dict):
                raise ValueError("итог задания — не объект")
        except (ValueError, RecursionError) as e:
            return "toolchain_failed", {"log": f"итог задания не читается: {e}"}
        return str(result.get("status", "toolchain_failed")), result
    if done.code == 137:
        return "oom", {}  # the container was killed by the kernel: the job ran out of memory
    if done.code == 124:
        return "timeout", {}  # the job's own time limit fired
    first = "контейнер задания не запущен" if done.code is None else f"контейнер задания завершился с кодом {done.code}"
    return "toolchain_failed", {"log": "\n".join([first, *done.output.splitlines()[-40:]])}


class JobRunner:
    """The queue of jobs; the containers are started by the launcher (decision 242)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._launch = make_launcher(settings)
        self._slots = FairSlots(
            settings.limits.concurrent_jobs,
            settings.guest.jobs_at_once,
            settings.guest.jobs_waiting,
            settings.limits.jobs_per_owner,
            settings.limits.testbenches_per_owner,
            settings.guest.jobs_per_guest,
        )
        self.stats = JobStats()

    @contextlib.asynccontextmanager
    async def job(
        self, op: str, request: dict[str, Any], sources: dict[str, str], owner: str = ""
    ) -> AsyncIterator[JobOutcome]:
        long = op == "testbench"  # may run longer than the queue wait (decision 228)
        queued_at = time.monotonic()
        try:
            await self._slots.acquire(owner, self.settings.limits.queue_seconds, long)
        except TimeoutError:
            raise Busy from None
        finally:
            self.stats.queued = self._slots.waited
        waited_ms = (time.monotonic() - queued_at) * 1000
        self.stats.started += 1
        self.stats.running += 1
        self.stats.max_running = max(self.stats.max_running, self.stats.running)
        try:
            async with self._launch(op, request, sources) as done:
                status, result = await asyncio.to_thread(read_outcome, done)
                yield JobOutcome(status, result, done.out_dir, done.wall_ms, waited_ms)
        finally:
            # Also after a repeated cancel: a lost slot would leave the owner "with a job running" and without its
            # place in the queue (decision 165).
            self.stats.running -= 1
            self._slots.release(owner, long)
