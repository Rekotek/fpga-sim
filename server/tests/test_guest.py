"""Builds without an account (decision 220): [guest] admits a request without the Authorization header on
/v1/check, /v1/build and the build files, and nowhere else."""

from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import Env, load_project
from fpgasim_server import api
from fpgasim_server.api import ApiError, Service
from fpgasim_server.config import GuestSettings, Limits

PROJECT = "blink3"


def guest_env(test_root: Path, **guest: Any) -> Env:  # noqa: ANN401
    return Env(test_root / uuid.uuid4().hex[:12], Limits(), guest=replace(GuestSettings(enabled=True), **guest))


def as_guest(env: Env, op: str, address: str = "203.0.113.7", **changes: Any) -> Any:  # noqa: ANN401
    return env.client.post(f"/v1/{op}", json={**load_project(PROJECT), **changes}, headers={"X-Real-IP": address})


def test_гости_выключены_по_умолчанию(env: Env) -> None:
    assert env.client.get("/v1/health").json() == {"status": "ok", "guest": False}
    response = env.client.post("/v1/build", json=load_project(PROJECT))
    assert response.status_code == 401 and response.json()["error"]["code"] == "UNAUTHORIZED"


def test_гость_собирает_и_берёт_файлы_сборки(test_root: Path) -> None:
    env = guest_env(test_root)
    assert env.client.get("/v1/health").json() == {"status": "ok", "guest": True}
    response = as_guest(env, "build")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok"
    assert env.client.get(body["artifacts"]["wasm"]).status_code == 200
    assert as_guest(env, "check").status_code == 200
    records = [r for r in env.log if r["op"] in ("build", "check", "artifacts")]
    assert {r["auth"] for r in records} == {"guest"}
    assert all("203.0.113.7" not in str(r) for r in env.log)


@pytest.mark.parametrize(
    ("method", "op"),
    [
        ("get", "info"),
        ("post", "testbench"),
        ("post", "assistant"),
        ("get", "llm/models"),
        ("post", "llm/chat/completions"),
        ("get", "projects"),
        ("post", "auth/logout"),
        ("get", "admin/users"),
        ("get", "artifacts/tb-" + "0" * 32 + "/dump.vcd"),
    ],
)
def test_гостю_закрыто_остальное(test_root: Path, method: str, op: str) -> None:
    env = guest_env(test_root)
    response = getattr(env.client, method)(f"/v1/{op}")
    assert response.status_code == 401, (op, response.text)
    if op.startswith("llm/"):  # /v1/llm answers errors in plain English text (decision 216)
        assert response.text.startswith("Sign in or add your own AI provider key")
    else:
        assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_неверная_метка_не_делает_гостем(test_root: Path) -> None:
    env = guest_env(test_root)
    for headers in (
        {"Authorization": "Bearer wrong"},
        {"Authorization": f"Bearer {env.disabled_key}"},
        {"Authorization": ""},
    ):
        response = env.client.post("/v1/build", json=load_project(PROJECT), headers=headers)
        assert response.status_code == 401, headers


def test_гости_с_разных_адресов_считаются_отдельно(test_root: Path) -> None:
    env = guest_env(test_root, checks_per_minute=1)
    assert as_guest(env, "check", "203.0.113.1").status_code == 200
    second = as_guest(env, "check", "203.0.113.1")
    assert second.status_code == 429 and second.json()["error"]["code"] == "RATE_LIMITED"
    assert as_guest(env, "check", "203.0.113.2").status_code == 200
    assert env.client.post("/v1/check", json=load_project(PROJECT), headers=env.auth).status_code == 200


def test_суточный_лимит_гостя_не_считает_сборки_из_кеша(test_root: Path) -> None:
    env = guest_env(test_root, builds_per_day=1, builds_per_minute=10)
    first = as_guest(env, "build")
    assert first.status_code == 200 and first.json()["cached"] is False
    again = as_guest(env, "build", "203.0.113.9")  # another guest: the same project comes from the cache
    assert again.status_code == 200 and again.json()["cached"] is True
    assert as_guest(env, "build", "203.0.113.9").status_code == 200  # a cache hit is not counted
    other = [*load_project(PROJECT)["files"], {"path": "note.v", "content": "// другой проект\n"}]
    over = as_guest(env, "build", files=other)  # not in the cache: it needs a job, and the day is used up
    assert over.status_code == 429 and over.json()["error"]["code"] == "RATE_LIMITED"
    assert over.json()["error"]["args"] == {"reason": "guestBuilds"}  # not "wait a minute" (decision 243)


def test_сборка_гостя_из_готовой_отвечает_после_суточного_лимита(test_root: Path) -> None:
    env = guest_env(test_root, builds_per_day=1, builds_per_minute=10)
    first = as_guest(env, "build").json()
    assert first["cached"] is False  # the day's one build
    other = [*load_project(PROJECT)["files"], {"path": "note.v", "content": "// другой проект\n"}]
    assert as_guest(env, "build", files=other).status_code == 429
    service = env.app.state.service
    counted, started = dict(service.guest_jobs), service.runner.stats.started
    for _ in range(2):  # a ready build takes no job: it answers a guest whose day is used up (decision 250)
        ready = as_guest(env, "build")
        assert ready.status_code == 200 and ready.json()["cached"] is True
        assert ready.json()["status"] == "ok" and ready.json()["buildId"] == first["buildId"]
        assert env.client.get(ready.json()["artifacts"]["wasm"]).status_code == 200
    # Neither a job nor a count: the day stays used up.
    assert service.guest_jobs == counted and service.runner.stats.started == started
    over = as_guest(env, "build", files=other)
    assert over.status_code == 429 and over.json()["error"]["args"] == {"reason": "guestBuilds"}


def test_минутный_лимит_гостя_считает_и_готовую_сборку_после_суточного(test_root: Path) -> None:
    env = guest_env(test_root, builds_per_day=1, builds_per_minute=2)
    assert as_guest(env, "build").json()["cached"] is False  # the day's one build
    assert as_guest(env, "build").json()["cached"] is True
    over = as_guest(env, "build")  # ready, but the third request of the minute
    assert over.status_code == 429 and "args" not in over.json()["error"]


def test_суточный_лимит_проверок_гостя(test_root: Path) -> None:
    env = guest_env(test_root, checks_per_day=1)
    assert as_guest(env, "check").status_code == 200  # the check ran a job: it is counted
    over = as_guest(env, "check")
    assert over.status_code == 429 and over.json()["error"]["code"] == "RATE_LIMITED"
    assert over.json()["error"]["args"] == {"reason": "guestChecks"}
    assert as_guest(env, "check", "203.0.113.9").status_code == 200  # another guest has its own count
    assert env.client.post("/v1/check", json=load_project(PROJECT), headers=env.auth).status_code == 200


def test_проверка_гостя_из_готовой_сборки_не_считается(test_root: Path) -> None:
    env = guest_env(test_root, checks_per_day=1)
    assert as_guest(env, "build").status_code == 200
    for _ in range(3):  # the build is in the cache: a check takes no job
        assert as_guest(env, "check").status_code == 200
    files = load_project(PROJECT)["files"]
    other = [*files, {"path": "note.v", "content": "// другой проект\n"}]
    assert as_guest(env, "check", files=other).status_code == 200  # not in the cache: a job, counted
    third = [*files, {"path": "note.v", "content": "// третий проект\n"}]
    over = as_guest(env, "check", files=third)
    assert over.status_code == 429 and over.json()["error"]["code"] == "RATE_LIMITED"
    assert as_guest(env, "check").status_code == 200  # a used-up day still answers from a ready build


def test_задание_гостя_после_полуночи_считается_в_новом_дне(test_root: Path) -> None:
    """A check let in before midnight and counted after it goes to the new day, which then holds it."""
    env = guest_env(test_root)
    service = env.app.state.service
    service.guest_day, service.guest_jobs = "2000-01-01", {"check:guest:x": 5}
    service.guest_day_add("guest:x", "check")
    assert service.guest_day != "2000-01-01" and service.guest_jobs == {"check:guest:x": 1}


def test_сводка_гостей_за_день(test_root: Path) -> None:
    """The summary (decision 244) comes when the day changes; a day without guests gives no line."""
    env = guest_env(test_root, builds_per_day=1)
    service = env.app.state.service
    assert as_guest(env, "build").status_code == 200
    assert as_guest(env, "build", "203.0.113.9").json()["cached"] is True
    other = [*load_project(PROJECT)["files"], {"path": "note.v", "content": "// другой проект\n"}]
    assert as_guest(env, "build", files=other).status_code == 429  # not in the cache: refused (decision 250)
    assert env.client.post("/v1/build", json=load_project(PROJECT), headers=env.auth).status_code == 200
    service.guest_day = "2000-01-01"
    service.guest_today()
    service.guest_day = "2000-01-02"
    service.guest_today()
    lines = [r for r in env.log if r["op"] == "guest-day"]
    assert [{k: v for k, v in r.items() if k != "time"} for r in lines] == [
        {"op": "guest-day", "day": "2000-01-01", "guests": 2, "builds": 1, "checks": 0, "cached": 1, "refused": 1}
    ]


def test_проект_гостя_меньше(test_root: Path) -> None:
    env = guest_env(test_root, max_project_bytes=64 * 1024)
    big = {"path": "big.v", "content": "// " + "x" * (100 * 1024) + "\n"}
    project = load_project(PROJECT)
    response = as_guest(env, "check", files=[*project["files"], big])
    assert response.status_code == 413 and response.json()["error"]["code"] == "PROJECT_TOO_LARGE"
    ok = env.client.post("/v1/check", json={**project, "files": [*project["files"], big]}, headers=env.auth)
    assert ok.status_code == 200, ok.text


# --- The file limit, the request's kind and origin, the guests' turn (decision 257) ---------------------


def test_файлы_сборки_гость_берёт_не_чаще_своего_лимита(test_root: Path) -> None:
    env = guest_env(test_root, artifacts_per_minute=3, builds_per_minute=10)
    url = as_guest(env, "build").json()["artifacts"]["wasm"]
    address = {"X-Real-IP": "203.0.113.7"}
    assert [env.client.get(url, headers=address).status_code for _ in range(4)] == [200, 200, 200, 429]
    refused = env.client.get(url, headers=address)
    assert refused.json()["error"]["code"] == "RATE_LIMITED"
    assert env.client.get(url, headers={"X-Real-IP": "203.0.113.8"}).status_code == 200  # another guest
    assert env.client.get(url, headers=env.auth).status_code == 200  # a key has its own count


def test_вторая_сборка_гостя_за_минуту_получает_оба_файла(test_root: Path) -> None:
    """The file limit is not the limit of builds: two files of each of three builds a minute are served."""
    env = guest_env(test_root)
    for _ in range(GuestSettings().builds_per_minute):
        files = as_guest(env, "build").json()["artifacts"]
        assert [env.client.get(u, headers={"X-Real-IP": "203.0.113.7"}).status_code for u in files.values()] == [
            200,
            200,
        ]


def test_файлы_сборки_ключ_берёт_не_чаще_своего_лимита(test_root: Path) -> None:
    env = Env(test_root / uuid.uuid4().hex[:12], Limits(artifacts_per_minute=2))
    body = env.client.post("/v1/build", json=load_project(PROJECT), headers=env.auth).json()
    url = body["artifacts"]["wasm"]
    assert [env.client.get(url, headers=env.auth).status_code for _ in range(3)] == [200, 200, 429]


@pytest.mark.parametrize("op", ["check", "build"])
def test_запрос_гостя_только_json(test_root: Path, op: str) -> None:
    """A page of another site can send text/plain without asking the server first; JSON it cannot."""
    env = guest_env(test_root, builds_per_minute=20)  # the minute limit counts the refused requests too
    body = json.dumps(load_project(PROJECT))
    address = {"X-Real-IP": "203.0.113.7"}
    for kind in ("text/plain", "application/x-www-form-urlencoded", "application/jsonx", ""):
        response = env.client.post(f"/v1/{op}", content=body, headers={**address, "Content-Type": kind})
        assert response.status_code == 400, kind
        assert response.json()["error"]["code"] == "BAD_REQUEST"
    for kind in ("application/json", "Application/JSON; charset=utf-8"):
        response = env.client.post(f"/v1/{op}", content=body, headers={**address, "Content-Type": kind})
        assert response.status_code == 200, (kind, response.text)
    # A key is not sent by another site's page without the server's consent: its requests are as before.
    keyed = env.client.post(f"/v1/{op}", content=body, headers={**env.auth, "Content-Type": "text/plain"})
    assert keyed.status_code == 200, keyed.text


def test_запрос_гостя_не_читается_до_проверки_вида(test_root: Path) -> None:
    """A body that is not JSON by its header is refused by the header: the answer does not depend on the body."""
    env = guest_env(test_root)
    for body in (json.dumps(load_project(PROJECT)), "{" * 100, ""):
        response = env.client.post("/v1/check", content=body, headers={"Content-Type": "text/plain"})
        assert response.status_code == 400 and "Content-Type" in response.json()["error"]["text"]
    assert [r["projectBytes"] for r in env.log if r["op"] == "check"] == [None, None, None]


def test_запрос_гостя_со_страницы_другого_сайта_отклонён(test_root: Path) -> None:
    env = guest_env(test_root)
    site = env.settings.cors_origins[0]
    assert as_guest_from(env, "https://other.example").status_code == 403
    assert as_guest_from(env, "null").status_code == 403
    assert as_guest_from(env, site).status_code == 200
    assert as_guest(env, "check").status_code == 200  # a program sends no Origin
    keyed = env.client.post(
        "/v1/check", json=load_project(PROJECT), headers={**env.auth, "Origin": "https://other.example"}
    )
    assert keyed.status_code == 200  # a key from elsewhere is the key holder's choice, as before


def as_guest_from(env: Env, origin: str) -> Any:  # noqa: ANN401
    return env.client.post("/v1/check", json=load_project(PROJECT), headers={"Origin": origin})


class Held:
    """`resolve` that waits for `release` in the requests of the project with the file `held.v`."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.release = threading.Event()
        self.entered = threading.Semaphore(0)
        real = api.resolve

        def resolve(files: dict[str, str], *args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
            if "held.v" in files:
                self.entered.release()
                assert self.release.wait(20)
            return real(files, *args, **kwargs)

        monkeypatch.setattr(api, "resolve", resolve)

    def project(self) -> dict[str, Any]:
        project = load_project(PROJECT)
        return {**project, "files": [*project["files"], {"path": "held.v", "content": "// held\n"}]}


def test_гости_разбирают_проекты_по_одному_а_ключ_не_ждёт(test_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = guest_env(test_root, requests_waiting=1)
    ready = as_guest(env, "build").json()  # a ready build of the plain project
    held = Held(monkeypatch)
    # One event loop for the requests of the test: they meet in the turn.
    with env.client, ThreadPoolExecutor(4) as pool:
        first = pool.submit(as_guest, env, "check", "203.0.113.1", **held.project())
        assert held.entered.acquire(timeout=10)
        # A key and an account do not stand in the guests' turn.
        assert env.client.post("/v1/check", json=load_project(PROJECT), headers=env.auth).status_code == 200
        # The next guest waits, also for a ready build; the one after it is refused at once.
        second = pool.submit(as_guest, env, "build", "203.0.113.2")
        deadline = time.monotonic() + 10
        while env.service.guest_turns_waiting < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert env.service.guest_turns_waiting == 1 and not second.done()
        third = as_guest(env, "check", "203.0.113.3")
        assert third.status_code == 503 and third.json()["error"]["code"] == "BUSY"
        held.release.set()
        assert first.result(20).status_code == 200
        answer = second.result(20)
        assert answer.status_code == 200 and answer.json()["cached"] is True
        assert answer.json()["buildId"] == ready["buildId"]
    assert env.service.guest_turns_waiting == 0
    assert as_guest(env, "check", "203.0.113.3").status_code == 200  # the turn is free again


def test_очередь_гостей_не_держит_ожидание_задания(test_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The turn covers reading and resolving the project, not the job: a guest whose job runs does not stop the
    ready build of another."""
    env = guest_env(test_root, requests_waiting=0)
    ready = as_guest(env, "build").json()
    entered, release = threading.Event(), threading.Event()
    real = env.service.build_meta

    async def slow(res: Any, owner: str) -> Any:  # noqa: ANN401
        if res.build_id != ready["buildId"]:
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
        return await real(res, owner)

    monkeypatch.setattr(env.service, "build_meta", slow)
    other = [*load_project(PROJECT)["files"], {"path": "note.v", "content": "// другой проект\n"}]
    with env.client, ThreadPoolExecutor(2) as pool:
        building = pool.submit(as_guest, env, "build", "203.0.113.1", files=other)
        assert entered.wait(10)
        answer = as_guest(env, "build", "203.0.113.2")
        assert answer.status_code == 200 and answer.json()["cached"] is True
        release.set()
        assert building.result(60).status_code == 200


def test_оборванный_запрос_гостя_держит_очередь_до_конца_разбора(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    """A dropped request: its thread still resolves, so the turn stays taken until the thread ends, and then it is
    given back."""
    service = Service(replace(env.settings, guest=GuestSettings(enabled=True)))
    held = Held(monkeypatch)
    body = json.dumps(held.project()).encode()

    class FakeRequest:
        headers = {"content-type": "application/json"}

        async def stream(self) -> Any:  # noqa: ANN401
            yield body

    async def run() -> None:
        dropped = asyncio.create_task(service.read_resolved(FakeRequest(), "guest:a", guest=True))  # type: ignore[arg-type]
        assert await asyncio.to_thread(held.entered.acquire, True, 10)
        dropped.cancel()
        await asyncio.sleep(0.1)
        assert service.guest_turns.locked()
        waiting = asyncio.create_task(service.read_resolved(FakeRequest(), "guest:a", guest=True))  # type: ignore[arg-type]
        await asyncio.sleep(0.1)
        assert not waiting.done()
        held.release.set()
        assert (await asyncio.wait_for(waiting, 20))[3].build_id
        assert not service.guest_turns.locked() and service.guest_turns_waiting == 0
        assert service.guest_turns_held == {}

        # A request refused while it holds the turn gives it back.
        class Large(FakeRequest):
            headers = {"content-type": "application/json", "content-length": str(10**9)}

        with pytest.raises(ApiError):
            await service.read_resolved(Large(), "guest:a", guest=True)  # type: ignore[arg-type]
        assert not service.guest_turns.locked()

    asyncio.run(run())


def test_отказ_чужой_странице_не_тратит_лимит_гостя(test_root: Path) -> None:
    """The visitor of another site's page keeps the minute limits: a refused request is not counted."""
    env = guest_env(test_root, checks_per_minute=1, artifacts_per_minute=1)
    url = as_guest(env, "build").json()["artifacts"]["wasm"]
    for _ in range(3):
        assert as_guest_from(env, "https://other.example").status_code == 403
        plain = env.client.post("/v1/check", content="{}", headers={"Content-Type": "text/plain"})
        assert plain.status_code == 400
        # A picture, a script or a "no-cors" fetch of another page; a link opened from it.
        for mode in ("no-cors", "navigate"):
            assert env.client.get(url, headers={"Sec-Fetch-Mode": mode}).status_code == 403
        assert env.client.get(url, headers={"Origin": "https://other.example"}).status_code == 403
    site = env.settings.cors_origins[0]
    assert as_guest_from(env, site).status_code == 200
    assert env.client.get(url, headers={"Origin": site, "Sec-Fetch-Mode": "cors"}).status_code == 200


def test_страница_на_адресе_сервера_остаётся_гостем(test_root: Path) -> None:
    """The interface and /v1 on one address: the page's Origin is the server's own address, in no list."""
    env = guest_env(test_root)
    own = {"Origin": "http://testserver", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-origin"}
    assert env.client.post("/v1/check", json=load_project(PROJECT), headers=own).status_code == 200
    other = {**own, "Origin": "http://testserver.example"}
    assert env.client.post("/v1/check", json=load_project(PROJECT), headers=other).status_code == 403


def test_один_гость_не_занимает_всю_очередь(test_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = guest_env(test_root, requests_per_guest=2)
    held = Held(monkeypatch)
    with env.client, ThreadPoolExecutor(4) as pool:
        first = pool.submit(as_guest, env, "check", "203.0.113.1", **held.project())
        assert held.entered.acquire(timeout=10)
        second = pool.submit(as_guest, env, "check", "203.0.113.1")
        deadline = time.monotonic() + 10
        while env.service.guest_turns_waiting < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        third = as_guest(env, "check", "203.0.113.1")
        assert third.status_code == 429 and third.json()["error"]["code"] == "RATE_LIMITED"
        other = pool.submit(as_guest, env, "check", "203.0.113.2")  # another guest still gets a place to wait
        while env.service.guest_turns_waiting < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert env.service.guest_turns_waiting == 2
        held.release.set()
        assert [f.result(20).status_code for f in (first, second, other)] == [200, 200, 200]
    assert env.service.guest_turns_held == {}
