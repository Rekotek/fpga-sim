"""Starting job containers (spec section 8.1, decision 242).

Access to the Docker socket equals root rights on the host, so in a deployment only this module's own process has it:

    python -m fpgasim_server.launcher serve    the process with the Docker socket, without a network
    python -m fpgasim_server.launcher probe    one trial job through it (deploy/remote.sh)

The service sends it a job over a Unix socket: the operation, the request and the texts of the files. It never sends a
path, an image or a flag: the launcher makes the job folder itself, in a place the service does not see. A folder the
service made could be a link to the root of the host by the time Docker binds it. The files of the result come back
over the same connection.

Without a launcher in the settings (the tests) the service starts the containers itself, by the same code.

One connection is one job. Request: a JSON line {"op", "size"}, then `size` bytes of JSON {"request", "sources"}.
Reply: a JSON line (Finished without the folder, with the sizes of what follows), then result.json as the job wrote
it, then the files. The service closes the connection to cancel the job.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cache import ARTIFACTS, TB_DUMP, read_untrusted
from .config import Settings, load_settings

JOB_USER = "10001:10001"
JOB_LABEL = "fpgasim.jobs"
OPERATIONS = frozenset({"build", "check", "testbench", "probe"})
MAX_RESULT_BYTES = 8 * 1024 * 1024
MAX_LINE_BYTES = 256 * 1024  # a JSON line of the protocol; the container's output in it is cut to MAX_OUTPUT_CHARS
MAX_REQUEST_BYTES = 64 * 1024 * 1024  # a project of the maximum size with every character escaped fits several times
MAX_OUTPUT_CHARS = 16 * 1024
# How long a job lives beyond the build limit if the service did not stop it (for example, the service restarted).
JOB_GRACE_SECONDS = 15
# The service margin over the testbench time: container start and stop. The job itself watches
# the time and returns the testbench output; the service stops the container only if the job did not finish.
TB_GRACE_SECONDS = 3
DISK_CHECK_SECONDS = 1.0
KILL_SECONDS = 20  # docker run ends within this time after docker kill
CONNECT_SECONDS = 10.0  # a job that comes while the launcher restarts waits this long for it
REPLY_GRACE_SECONDS = 60  # the launcher's margin over the job time: preparing, killing, sending the files


@dataclass(frozen=True)
class Finished:
    """How the container ended, before anybody read what the job says about itself."""

    code: int | None  # exit code of docker run; None if the launcher did not answer
    timed_out: bool
    over_disk: bool
    output: str  # the end of the container's output
    result: bytes | None  # result.json as is: untrusted data
    result_error: str | None  # why result.json was not taken
    out_dir: Path  # the files of the job; exists while the context is open
    wall_ms: float


type Launch = Callable[[str, dict[str, Any], dict[str, str]], AbstractAsyncContextManager[Finished]]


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


def check_job(op: object, request: object, sources: object) -> None:
    """The launcher does not rely on the checks of the service."""
    if op not in OPERATIONS:
        raise ValueError("неизвестная операция")
    if not isinstance(request, dict) or not isinstance(sources, dict):
        raise ValueError("запрос или файлы — не объект")
    for path, text in sources.items():
        parts = path.split("/")
        if not isinstance(text, str) or "\0" in path or any(part in ("", ".", "..") for part in parts):
            raise ValueError("недопустимый файл задания")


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


async def _kill(name: str) -> None:
    killer = await asyncio.create_subprocess_exec(
        "docker", "kill", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    await killer.wait()


class LocalLauncher:
    """Starts the containers itself: inside the launcher process, or in the service when it has no launcher."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.jobs_dir = settings.data_dir / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        # Job folders hold users' sources, and the build files are taken from them: other users of the machine have
        # no access there. The job container gets the folder bound directly; it does not need access to the parent.
        os.chmod(self.jobs_dir, 0o700)
        self.cleanup_leftovers()

    def cleanup_leftovers(self) -> None:
        """Leftovers of a previous run: job containers and their folders (spec section 8.1).

        The process may have been stopped in the middle of a job (deployment, crash). It finds its containers by label.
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
    async def run(self, op: str, request: dict[str, Any], sources: dict[str, str]) -> AsyncIterator[Finished]:
        limits = self.settings.limits
        budget = budget_for(self.settings, op)
        job_id = uuid.uuid4().hex
        job_dir = self.jobs_dir / job_id
        name = f"fpgasim-job-{job_id}"
        proc: asyncio.subprocess.Process | None = None
        try:
            payload = {
                **request,
                "maxWasmBytes": limits.max_wasm_bytes,
                "jobs": budget.cpus,
                "maxSeconds": budget.job_seconds,
            }
            preparing = asyncio.ensure_future(asyncio.to_thread(_prepare, job_dir, payload, sources))
            try:
                await asyncio.shield(preparing)
            except asyncio.CancelledError:
                # The thread goes on after a cancel: the folder is removed only when nothing writes to it any more.
                await asyncio.wait({preparing})
                raise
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
                        await _kill(name)
                        return

            watcher = asyncio.create_task(watch_disk())
            try:
                output, _ = await asyncio.wait_for(proc.communicate(), budget.seconds)
            except TimeoutError:
                timed_out = True
                await _kill(name)
                try:
                    output, _ = await asyncio.wait_for(proc.communicate(), KILL_SECONDS)
                except TimeoutError:
                    # docker kill did not find the container (not created yet):
                    # what remains is to kill docker run itself.
                    proc.kill()
                    output, _ = await proc.communicate()
            finally:
                watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher
            # The last check is after the job: a short job could fit between checks.
            if not over_disk and await asyncio.to_thread(tree_bytes, job_dir) > limits.job_disk_bytes:
                over_disk = True
            wall_ms = (time.monotonic() - started) * 1000
            result: bytes | None = None
            result_error: str | None = None
            if not over_disk and not timed_out and os.path.lexists(job_dir / "result.json"):
                # The job folder is untrusted data: the result is read without following links and with a limit.
                try:
                    result = await asyncio.to_thread(read_untrusted, job_dir / "result.json", MAX_RESULT_BYTES)
                except OSError as e:
                    result_error = str(e)
            tail = output.decode("utf-8", "replace")[-MAX_OUTPUT_CHARS:]
            yield Finished(proc.returncode, timed_out, over_disk, tail, result, result_error, job_dir / "out", wall_ms)
        finally:
            if proc is not None and proc.returncode is None:
                # The job was cancelled (the service is stopping): the container must not keep running.
                # A client disconnect does not get here: uvicorn does not cancel the handler, the build
                # runs to the end and lands in the cache.
                with contextlib.suppress(Exception):
                    await asyncio.shield(_kill(name))
            # Shielded: the service hangs up right after the reply, and a cancel that comes before the thread starts
            # would leave the folder for good.
            await asyncio.shield(asyncio.to_thread(shutil.rmtree, job_dir, True))


# --- The launcher process -------------------------------------------------------------------


def _files(settings: Settings, done: Finished) -> dict[str, bytes]:
    """The files a job may leave. A link, a special file or one over its limit is left out, as if it was not there."""
    limits = settings.limits
    known = {**dict.fromkeys(ARTIFACTS, limits.max_wasm_bytes), TB_DUMP: limits.tb_vcd_bytes}
    files: dict[str, bytes] = {}
    if done.result is None or done.out_dir.is_symlink():
        return files
    for name, limit in known.items():
        with contextlib.suppress(OSError):
            files[name] = read_untrusted(done.out_dir / name, limit)
    return files


class LauncherServer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.local = LocalLauncher(settings)
        # The queue is in the service; this only keeps the promise of the limit if the service does not.
        self.slots = asyncio.Semaphore(settings.limits.concurrent_jobs)
        self.connections: set[asyncio.Task[None]] = set()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self.connections.add(task)
        try:
            await self._job(reader, writer)
        except (ValueError, KeyError, TypeError, OSError, EOFError) as e:
            # The text of the request does not go into the log: it is the source of a project.
            print(f"launcher: задание не выполнено: {type(e).__name__}", file=sys.stderr, flush=True)
        finally:
            self.connections.discard(task)
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    async def stop(self) -> None:
        """Cancels the running jobs and waits until their containers and folders are gone."""
        running = set(self.connections)
        for task in running:
            task.cancel()
        if running:
            await asyncio.wait(running)

    async def _job(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = json.loads(await reader.readline())
        op, size = head["op"], head["size"]
        if type(size) is not int or not 0 < size <= MAX_REQUEST_BYTES:
            raise ValueError("размер запроса")
        body = json.loads(await reader.readexactly(size))
        request, sources = body["request"], body["sources"]
        check_job(op, request, sources)

        replied = False

        async def work() -> None:
            nonlocal replied
            async with self.slots, self.local.run(op, request, sources) as done:
                files = await asyncio.to_thread(_files, self.settings, done)
                reply = {
                    "code": done.code, "timedOut": done.timed_out, "overDisk": done.over_disk, "output": done.output,
                    "resultError": done.result_error, "wallMs": done.wall_ms,
                    "result": None if done.result is None else len(done.result),
                    "files": {name: len(data) for name, data in files.items()},
                }  # fmt: skip
                writer.write(json.dumps(reply).encode() + b"\n" + (done.result or b""))
                for data in files.values():
                    writer.write(data)
                    await writer.drain()
                replied = True

        job = asyncio.create_task(work())
        gone = asyncio.create_task(reader.read(1))  # the service sends nothing more: this ends when it hangs up
        try:
            await asyncio.wait({job, gone}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            gone.cancel()
            # After the reply the service hangs up as a rule: what is left is the cleanup, and it is not cancelled.
            if not replied:
                job.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await job


async def serve(settings: Settings, socket: Path) -> None:
    server = LauncherServer(settings)
    socket.unlink(missing_ok=True)
    # The mode comes from the umask, not from chmod: the service can write this folder, and chmod follows a link.
    before = os.umask(0o177)
    try:
        listener = await asyncio.start_unix_server(
            server.handle, path=socket, limit=MAX_LINE_BYTES, start_serving=False
        )
    finally:
        os.umask(before)
    await listener.start_serving()
    try:
        await asyncio.Event().wait()  # until the task is cancelled
    finally:
        listener.close()
        await server.stop()


async def serve_until_stopped(settings: Settings, socket: Path) -> None:
    """The process is the first of its container: without a handler SIGTERM would not reach it."""
    task = asyncio.ensure_future(serve(settings, socket))
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    with contextlib.suppress(asyncio.CancelledError):
        await task


# --- The service's side -----------------------------------------------------------------------


class SocketLauncher:
    """Sends the jobs to the launcher process. The files of a result live in the service's own folder."""

    def __init__(self, settings: Settings, socket: Path) -> None:
        self.settings = settings
        self.socket = socket
        self.results_dir = settings.data_dir / "results"
        self.results_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    def cleanup_leftovers(self) -> None:
        """Only at the start of the service: the trial job of a deployment runs next to the jobs of a live one."""
        for leftover in self.results_dir.iterdir():
            shutil.rmtree(leftover, ignore_errors=True)

    @contextlib.asynccontextmanager
    async def run(self, op: str, request: dict[str, Any], sources: dict[str, str]) -> AsyncIterator[Finished]:
        folder = self.results_dir / uuid.uuid4().hex
        try:
            await asyncio.to_thread(folder.mkdir)
            try:
                async with asyncio.timeout(budget_for(self.settings, op).seconds + REPLY_GRACE_SECONDS):
                    done = await self._exchange(op, request, sources, folder)
            except (OSError, ValueError, KeyError, EOFError) as e:  # TimeoutError is an OSError
                text = f"сервис запуска заданий не ответил: {type(e).__name__}"
                done = Finished(None, False, False, text, None, None, folder, 0.0)
            yield done
        finally:
            await asyncio.shield(asyncio.to_thread(shutil.rmtree, folder, True))

    async def _connect(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        deadline = time.monotonic() + CONNECT_SECONDS
        while True:
            try:
                return await asyncio.open_unix_connection(self.socket, limit=MAX_LINE_BYTES)
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() > deadline:
                    raise
                await asyncio.sleep(0.2)

    async def _exchange(self, op: str, request: dict[str, Any], sources: dict[str, str], folder: Path) -> Finished:
        body = await asyncio.to_thread(lambda: json.dumps({"request": request, "sources": sources}).encode())
        reader, writer = await self._connect()
        try:
            writer.write(json.dumps({"op": op, "size": len(body)}).encode() + b"\n" + body)
            await writer.drain()
            head = json.loads(await reader.readline())
            size = head["result"]
            result = None if size is None else await reader.readexactly(size)
            for name, length in head["files"].items():
                if name not in ARTIFACTS and name != TB_DUMP:
                    raise ValueError("неизвестный файл результата")
                data = await reader.readexactly(length)
                await asyncio.to_thread((folder / name).write_bytes, data)
            return Finished(
                head["code"], head["timedOut"], head["overDisk"], head["output"], result, head["resultError"], folder,
                head["wallMs"],
            )  # fmt: skip
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()


def make_launcher(settings: Settings) -> Launch:
    if settings.launcher is not None:
        remote = SocketLauncher(settings, settings.launcher)
        remote.cleanup_leftovers()
        return remote.run
    return LocalLauncher(settings).run


async def probe(settings: Settings, socket: Path) -> bool:
    """One trial job: the socket, Docker, the image and the way back of the result all work."""
    async with SocketLauncher(settings, socket).run("probe", {}, {"top.v": "module top; endmodule\n"}) as done:
        ok = done.code == 0 and done.result is not None and json.loads(done.result).get("status") == "ok"
        if not ok:
            print(f"пробное задание не выполнено: код {done.code}: {done.output[-2000:]}", file=sys.stderr)
        return ok


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("serve", "probe"):
        print(__doc__, file=sys.stderr)
        return 2
    settings = load_settings()
    if settings.launcher is None:
        print("не задан сокет: переменная FPGASIM_LAUNCHER", file=sys.stderr)
        return 2
    if sys.argv[1] == "probe":
        return 0 if asyncio.run(probe(settings, settings.launcher)) else 1
    # The service can write the settings file, so what decides which folder and image reach Docker comes only from
    # the environment the deployment gives.
    if missing := [name for name in ("FPGASIM_IMAGE", "FPGASIM_DATA_DIR") if not os.environ.get(name)]:
        print(f"не заданы переменные: {', '.join(missing)}", file=sys.stderr)
        return 2
    asyncio.run(serve_until_stopped(settings, settings.launcher))
    return 0


if __name__ == "__main__":
    sys.exit(main())
