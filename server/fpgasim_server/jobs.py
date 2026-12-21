"""Running jobs in one-shot containers (spec section 8.1).

The service creates a job folder, puts the request and the project files in it, starts a container
with docker run and waits for it to end. Foreign code runs only inside the container.
The job folder path must be the same in the service container and on the host: the volume is bound by it.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import subprocess
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cache import read_untrusted
from .config import Settings

JOB_USER = "10001:10001"
MAX_RESULT_BYTES = 8 * 1024 * 1024
JOB_LABEL = "fpgasim.jobs"
# How long a job lives beyond the build limit if the service did not stop it (for example, the service restarted).
JOB_GRACE_SECONDS = 15
# The service margin over the testbench time: container start and stop. The job itself watches
# the time and returns the testbench output; the service stops the container only if the job did not finish.
TB_GRACE_SECONDS = 3
DISK_CHECK_SECONDS = 1.0


def tree_bytes(root: Path) -> int:
    """Size of a job folder: regular files, without following links."""
    total = 0
    stack = [root]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):
                        total += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
    return total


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


@dataclass(frozen=True)
class JobBudget:
    """Time, memory and cores of one job."""

    seconds: float  # service limit: past it the container is stopped
    memory_mb: int
    cpus: int
    job_seconds: int  # limit of the job itself (maxSeconds)


def budget_for(settings: Settings, op: str) -> JobBudget:
    limits = settings.limits
    if op == "testbench":
        seconds = limits.tb_seconds + TB_GRACE_SECONDS
        return JobBudget(seconds, limits.tb_memory_mb, limits.tb_cpus, int(seconds) + JOB_GRACE_SECONDS)
    return JobBudget(
        limits.build_seconds, limits.build_memory_mb, limits.build_cpus, int(limits.build_seconds) + JOB_GRACE_SECONDS
    )


def docker_command(settings: Settings, name: str, job_dir: Path, op: str) -> list[str]:
    budget = budget_for(settings, op)
    return [
        "docker", "run", "--rm", "--name", name,
        # The image must be on the machine: the service does not pull it. The label tells jobs of this service apart
        # from jobs of another service running on the same machine (tests, a local server).
        "--pull", "never", "--label", f"{JOB_LABEL}={settings.data_dir}",
        "--network", "none",
        "--cpus", str(budget.cpus),
        "--memory", f"{budget.memory_mb}m", "--memory-swap", f"{budget.memory_mb}m",
        "--pids-limit", "256", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--user", JOB_USER, "--read-only", "--tmpfs", "/tmp:size=256m",
        # The job user has no home folder, and Emscripten and clang look for it.
        "-e", "HOME=/tmp",
        "-v", f"{job_dir}:/work",
        settings.image, "/opt/fpgasim/bin/job", op,
    ]  # fmt: skip


def _prepare(job_dir: Path, request: dict[str, Any], sources: dict[str, str]) -> None:
    src = job_dir / "src"
    src.mkdir(parents=True)
    for path, text in sources.items():
        target = src / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    (job_dir / "request.json").write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
    # The job runs as another user: it reads everything, writes to the folder root.
    for root, dirs, names in os.walk(job_dir):
        for d in dirs:
            os.chmod(Path(root) / d, 0o755)
        for n in names:
            os.chmod(Path(root) / n, 0o644)
    os.chmod(job_dir, 0o777)


class JobRunner:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.jobs_dir = settings.data_dir / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        # Job folders hold users' sources, and the service takes build files from them:
        # other users of the machine have no access there. The job container gets the folder bound
        # directly; it does not need access to the parent.
        os.chmod(self.jobs_dir, 0o700)
        self.cleanup_leftovers()
        self._slots = FairSlots(
            settings.limits.concurrent_jobs,
            settings.guest.jobs_at_once,
            settings.guest.jobs_waiting,
            settings.limits.jobs_per_owner,
            settings.limits.testbenches_per_owner,
            settings.guest.jobs_per_guest,
        )
        self.stats = JobStats()

    def cleanup_leftovers(self) -> None:
        """Leftovers of a previous service run: job containers and their folders (spec section 8.1).

        The service may have been stopped in the middle of a job (deployment, crash). It finds its containers by label.
        """
        try:
            found = subprocess.run(
                ["docker", "ps", "-q", "--filter", f"label={JOB_LABEL}={self.settings.data_dir}"],
                capture_output=True, text=True, timeout=20,
            )  # fmt: skip
            ids = found.stdout.split()
            if ids:
                subprocess.run(["docker", "kill", *ids], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
        for leftover in self.jobs_dir.iterdir():
            shutil.rmtree(leftover, ignore_errors=True)

    @contextlib.asynccontextmanager
    async def job(
        self, op: str, request: dict[str, Any], sources: dict[str, str], owner: str = ""
    ) -> AsyncIterator[JobOutcome]:
        limits = self.settings.limits
        budget = budget_for(self.settings, op)
        long = op == "testbench"  # may run longer than the queue wait (decision 228)
        # Everything that can fail before the slot is guarded comes before the slot is taken.
        job_id = uuid.uuid4().hex
        job_dir = self.jobs_dir / job_id
        name = f"fpgasim-job-{job_id}"
        queued_at = time.monotonic()
        try:
            await self._slots.acquire(owner, limits.queue_seconds, long)
        except TimeoutError:
            raise Busy from None
        finally:
            self.stats.queued = self._slots.waited
        waited_ms = (time.monotonic() - queued_at) * 1000
        self.stats.started += 1
        self.stats.running += 1
        self.stats.max_running = max(self.stats.max_running, self.stats.running)
        proc: asyncio.subprocess.Process | None = None
        try:
            payload = {
                **request,
                "maxWasmBytes": limits.max_wasm_bytes,
                "jobs": budget.cpus,
                "maxSeconds": budget.job_seconds,
            }
            await asyncio.to_thread(_prepare, job_dir, payload, sources)
            started = time.monotonic()
            proc = await asyncio.create_subprocess_exec(
                *docker_command(self.settings, name, job_dir, op),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            timed_out = False
            over_disk = False

            async def watch_disk() -> None:
                # The job folder is on the machine disk, and the container file system does not limit it:
                # a job that writes too much is stopped.
                nonlocal over_disk
                while True:
                    await asyncio.sleep(DISK_CHECK_SECONDS)
                    if await asyncio.to_thread(tree_bytes, job_dir) > limits.job_disk_bytes:
                        over_disk = True
                        killer = await asyncio.create_subprocess_exec(
                            "docker", "kill", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
                        )
                        await killer.wait()
                        return

            watcher = asyncio.create_task(watch_disk())
            try:
                output, _ = await asyncio.wait_for(proc.communicate(), budget.seconds)
            except TimeoutError:
                timed_out = True
                killer = await asyncio.create_subprocess_exec(
                    "docker", "kill", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
                )
                await killer.wait()
                try:
                    output, _ = await asyncio.wait_for(proc.communicate(), 20)
                except TimeoutError:
                    # docker kill did not find the container (not created yet):
                    # what remains is to kill docker run itself.
                    proc.kill()
                    output, _ = await proc.communicate()
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher
            # The last check is after the job: a short job could fit between checks.
            if not over_disk and await asyncio.to_thread(tree_bytes, job_dir) > limits.job_disk_bytes:
                over_disk = True
            wall_ms = (time.monotonic() - started) * 1000
            result: dict[str, Any] = {}
            status: str
            result_file = job_dir / "result.json"
            if over_disk:
                status = "disk"
            elif timed_out:
                status = "timeout"
            elif os.path.lexists(result_file):
                # The job folder is untrusted data: the result is read without following links and with a limit.
                try:
                    raw = await asyncio.to_thread(read_untrusted, result_file, MAX_RESULT_BYTES)
                    result = json.loads(raw.decode("utf-8"))
                    if not isinstance(result, dict):
                        raise ValueError("итог задания — не объект")
                    status = str(result.get("status", "toolchain_failed"))
                except (OSError, ValueError) as e:
                    status, result = "toolchain_failed", {"log": f"итог задания не читается: {e}"}
            elif proc.returncode == 137:
                # The container was killed by the kernel: the job ran out of memory.
                status = "oom"
            elif proc.returncode == 124:
                # The job's own time limit fired.
                status = "timeout"
            else:
                status = "toolchain_failed"
                tail = output.decode("utf-8", "replace").splitlines()[-40:]
                result = {"log": "\n".join([f"контейнер задания завершился с кодом {proc.returncode}", *tail])}
            yield JobOutcome(status, result, job_dir / "out", wall_ms, waited_ms)
        finally:
            try:
                if proc is not None and proc.returncode is None:
                    # The handler was cancelled (the service is stopping): the container must not keep running.
                    # A client disconnect does not get here: uvicorn does not cancel the handler, the build
                    # runs to the end and lands in the cache.
                    with contextlib.suppress(Exception):
                        killer = await asyncio.shield(
                            asyncio.create_subprocess_exec(
                                "docker", "kill", name,
                                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                            )
                        )  # fmt: skip
                        await asyncio.shield(killer.wait())
            finally:
                # A repeated cancel during docker kill must not lose the slot: the owner would stay
                # "with a job running" and lose its place in the queue (decision 165).
                self.stats.running -= 1
                self._slots.release(owner, long)
            await asyncio.to_thread(shutil.rmtree, job_dir, True)
