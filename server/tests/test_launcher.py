"""The launcher process (decision 242): the service without the Docker socket sends it jobs over a Unix socket."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import socket as sockets
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import Env, load_project, one
from fastapi.testclient import TestClient
from fpgasim_server import launcher
from fpgasim_server.api import create_app
from fpgasim_server.config import load_settings
from fpgasim_server.launcher import Finished, SocketLauncher, check_job, docker_command, probe, serve


class Running:
    """A launcher in its own thread and event loop, with its own data folder, as in its own container."""

    def __init__(self, env: Env, root: Path) -> None:
        # A Unix socket path is at most about 100 bytes, shorter than the test folder may be.
        self.socket = Path(tempfile.mkdtemp()) / "l.sock"
        self.settings = replace(env.settings, data_dir=root)
        self.loop = asyncio.new_event_loop()
        self.task: asyncio.Task[None] | None = None
        self.thread = threading.Thread(target=self._run)
        self.thread.start()
        deadline = time.monotonic() + 20
        while not self.answers():
            assert time.monotonic() < deadline
            time.sleep(0.02)

    def answers(self) -> bool:
        with sockets.socket(sockets.AF_UNIX) as probe_socket:
            return probe_socket.connect_ex(str(self.socket)) == 0

    def _run(self) -> None:
        async def main() -> None:
            self.task = asyncio.current_task()
            await serve(self.settings, self.socket)

        # The runner also waits for the threads that remove the job folders, as asyncio.run does in the real process.
        with contextlib.suppress(asyncio.CancelledError), asyncio.Runner(loop_factory=lambda: self.loop) as runner:
            runner.run(main())

    def stop(self) -> None:
        assert self.task is not None
        if not self.thread.is_alive():
            return
        self.loop.call_soon_threadsafe(self.task.cancel)
        self.thread.join(20)

    def wait_idle(self) -> None:
        """The launcher cleans up after its reply."""
        deadline = time.monotonic() + 20
        while self.containers() or self.folders():
            assert time.monotonic() < deadline
            time.sleep(0.05)

    def folders(self) -> list[Path]:
        return list((self.settings.data_dir / "jobs").iterdir())

    def containers(self) -> list[str]:
        label = f"label={launcher.JOB_LABEL}={self.settings.data_dir}"
        found = subprocess.run(["docker", "ps", "-q", "--filter", label], capture_output=True, text=True, check=True)
        return found.stdout.split()


@pytest.fixture
def pair(test_root: Path) -> Iterator[tuple[Env, Running]]:
    env = Env(test_root / uuid.uuid4().hex[:12])
    running = Running(env, env.root / "launcher")
    env.settings = replace(env.settings, launcher=running.socket)
    env.app = create_app(env.settings, env.log.append)
    env.client = TestClient(env.app)
    yield env, running
    running.stop()


def test_сборка_проверка_и_тестбенч_через_сервис_запуска(pair: tuple[Env, Running]) -> None:
    env, running = pair
    assert env.check("blink3")["status"] == "ok"
    body = env.build("blink3")
    assert body["status"] == "ok", body
    for path in body["artifacts"].values():
        response = env.client.get(path, headers=env.auth)
        assert response.status_code == 200 and len(response.content) > 1000
    wrong = env.build("syntax_error")
    assert wrong["status"] == "failed" and any(d["line"] for d in wrong["diagnostics"])
    bench = env.post("testbench", {**load_project("blink3"), "testbench": "tb_top.v"})
    assert bench["status"] == "ok" and bench["vcd"], bench
    assert env.client.get(bench["vcd"], headers=env.auth).content.startswith(b"$")
    # Nothing is left on either side, and the service made no job folder of its own
    running.wait_idle()
    assert not any((env.settings.data_dir / "results").iterdir())
    # (the empty "jobs" is from the first app of Env, made without a launcher).
    assert not any((env.settings.data_dir / "jobs").iterdir())
    assert asyncio.run(probe(env.settings, running.socket)) is True


def test_сервис_запуска_не_отвечает(pair: tuple[Env, Running], monkeypatch: pytest.MonkeyPatch) -> None:
    env, running = pair
    assert running.socket.stat().st_mode & 0o777 == 0o600
    monkeypatch.setattr(launcher, "CONNECT_SECONDS", 0.3)
    running.stop()
    body = env.build("ok")
    failure = one(body, "TOOLCHAIN_FAILED")
    assert body["status"] == "failed" and "сервис запуска заданий не ответил" in failure["original"]
    assert asyncio.run(probe(env.settings, running.socket)) is False
    # The failure is not cached: with the launcher back the same project builds.
    assert env.build("ok")["cached"] is False


def test_остановка_сервиса_запуска_убирает_контейнер(env: Env) -> None:
    """SIGTERM of a deployment: the process stops its containers itself, before Docker's 10 s end."""
    folder = env.root / f"stop-{uuid.uuid4().hex[:8]}"
    socket = Path(tempfile.mkdtemp()) / "l.sock"
    variables = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(Path(launcher.__file__).parents[1]),
        "FPGASIM_IMAGE": env.settings.image,
        "FPGASIM_DATA_DIR": str(folder),
        "FPGASIM_LAUNCHER": str(socket),
    }
    proc = subprocess.Popen([sys.executable, "-m", "fpgasim_server.launcher", "serve"], env=variables)
    settings = replace(env.settings, data_dir=folder)
    label = f"label={launcher.JOB_LABEL}={folder}"

    def containers() -> str:
        return subprocess.run(["docker", "ps", "-q", "--filter", label], capture_output=True, text=True).stdout

    async def stop_in_the_middle() -> Finished:
        request = {"files": ["tb.v"], "roots": ["t"], "includeDirs": ["."], "defines": {}, "tbSeconds": 60,
                   "maxOutputBytes": 1000, "maxVcdBytes": 1000}  # fmt: skip

        async def job() -> Finished:
            sources = {"tb.v": "module t; initial forever #1; endmodule\n"}
            async with SocketLauncher(settings, socket).run("testbench", request, sources) as done:
                return done

        running = asyncio.create_task(job())
        while not await asyncio.to_thread(containers):
            await asyncio.sleep(0.05)
        proc.terminate()
        return await running

    try:
        done = asyncio.run(asyncio.wait_for(stop_in_the_middle(), 40))
        assert done.code is None and "не ответил" in done.output
        assert proc.wait(9) == 0
        assert containers() == "" and list((folder / "jobs").iterdir()) == []
    finally:
        proc.kill()


def test_закрытое_соединение_останавливает_контейнер(pair: tuple[Env, Running]) -> None:
    _, running = pair
    request = {"files": ["tb.v"], "roots": ["tb_loop"], "includeDirs": ["."], "defines": {}, "tbSeconds": 60,
               "maxOutputBytes": 1000, "maxVcdBytes": 1000}  # fmt: skip
    body = json.dumps({"request": request, "sources": {"tb.v": "module tb_loop; initial forever #1; endmodule\n"}})

    async def hang_up() -> None:
        _, writer = await asyncio.open_unix_connection(running.socket)
        writer.write(json.dumps({"op": "testbench", "size": len(body)}).encode() + b"\n" + body.encode())
        await writer.drain()
        for _ in range(200):
            if await asyncio.to_thread(running.containers):
                break
            await asyncio.sleep(0.05)
        else:
            raise AssertionError("контейнер не появился")
        writer.close()

    asyncio.run(hang_up())
    running.wait_idle()


def test_сервис_запуска_не_берёт_чужие_пути_и_операции() -> None:
    check_job("build", {}, {"top.v": "", "a/b.v": ""})
    for path in ("../x", "/etc/x", "a/../../x", "a//b", "", ".", "a/.", "a\0b"):
        with pytest.raises(ValueError, match="файл"):
            check_job("build", {}, {path: ""})
    for op in ("pch", "run", None, "build "):
        with pytest.raises(ValueError, match="операция"):
            check_job(op, {}, {})
    with pytest.raises(ValueError, match="объект"):
        check_job("build", [], {})


def test_негодный_запрос_не_роняет_сервис_запуска(pair: tuple[Env, Running]) -> None:
    env, running = pair

    async def send(data: bytes) -> bytes:
        reader, writer = await asyncio.open_unix_connection(running.socket)
        writer.write(data)
        writer.write_eof()
        answer = await asyncio.wait_for(reader.read(), 10)
        writer.close()
        return answer

    bad = json.dumps({"request": {}, "sources": {"../../evil": "x"}}).encode()
    for data in (
        b"", b"{\n", b"[]\n", b'{"op":"build","size":-1}\n', b'{"op":"build","size":99999999999}\n',
        b'{"op":"build","size":true}\n', b'{"op":"build","size":5}\nab', b"x" * 400_000,
        json.dumps({"op": "build", "size": len(bad)}).encode() + b"\n" + bad,
    ):  # fmt: skip
        assert asyncio.run(send(data)) == b""
    assert running.folders() == [] and not (running.settings.data_dir / "evil").exists()
    assert asyncio.run(probe(env.settings, running.socket)) is True


def test_файлы_задания_без_ссылок_и_сверх_предела(env: Env, tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "sim.wasm").write_bytes(b"wasm")
    (out / "sim.mjs").symlink_to("/etc/passwd")
    (out / "other").write_bytes(b"x")
    settings = replace(env.settings, limits=replace(env.settings.limits, tb_vcd_bytes=3))
    (out / "dump.vcd").write_bytes(b"four")

    def done(result: bytes | None, folder: Path) -> Finished:
        return Finished(0, False, False, "", result, None, folder, 1.0)

    assert launcher._files(settings, done(b"{}", out)) == {"sim.wasm": b"wasm"}
    assert launcher._files(settings, done(None, out)) == {}
    link = tmp_path / "link"
    link.symlink_to(out)
    assert launcher._files(settings, done(b"{}", link)) == {}


def test_образ_и_папка_сервиса_запуска_из_окружения(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The service can write config.toml: an image or a folder from there must not reach Docker."""
    config = tmp_path / "config.toml"
    config.write_text('[server]\nimage = "evil:1"\ndata_dir = "/"\n')
    env = {"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "fpgasim-build:x", "FPGASIM_DATA_DIR": "/data"}
    settings = load_settings({**env, "FPGASIM_LAUNCHER": "/run/l.sock"})
    assert (settings.image, settings.data_dir, settings.launcher) == (
        "fpgasim-build:x",
        Path("/data"),
        Path("/run/l.sock"),
    )
    text = " ".join(docker_command(settings, "n", settings.data_dir / "jobs" / "x", "build"))
    assert "evil" not in text and "-v /data/jobs/x:/work" in text
    for name in ("FPGASIM_IMAGE", "FPGASIM_DATA_DIR"):
        for key in [k for k in os.environ if k.startswith("FPGASIM_")]:
            monkeypatch.delenv(key)
        for key, value in {**env, "FPGASIM_LAUNCHER": str(tmp_path / "l.sock")}.items():
            if key != name:
                monkeypatch.setenv(key, value)
        monkeypatch.setattr("sys.argv", ["launcher", "serve"])
        assert launcher.main() == 2


def test_остатки_результатов_убираются_при_старте(env: Env, tmp_path: Path) -> None:
    settings = replace(env.settings, data_dir=tmp_path)
    (tmp_path / "results" / "old").mkdir(parents=True)
    remote = SocketLauncher(settings, tmp_path / "l.sock")
    # The trial job of a deployment makes its own SocketLauncher next to a live service: it removes nothing.
    assert (tmp_path / "results" / "old").is_dir()
    remote.cleanup_leftovers()
    assert list((tmp_path / "results").iterdir()) == []
