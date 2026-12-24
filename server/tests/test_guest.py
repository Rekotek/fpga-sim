"""Builds without an account (decision 220): [guest] admits a request without the Authorization header on
/v1/check, /v1/build and the build files, and nowhere else."""

from __future__ import annotations

import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import Env, load_project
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
