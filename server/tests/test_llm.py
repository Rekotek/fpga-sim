"""The agent lab's model relay /v1/llm (decisions 211, 216): the translation between the OpenAI format and the
Messages API, the settings, the dollar counts and the operation with the scripted model."""

from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

import pytest
from conftest import Env
from fpgasim_server.api import guest_owner
from fpgasim_server.assistant import Reply
from fpgasim_server.config import LlmSettings, load_settings
from fpgasim_server.llm import FakeLabModel, to_anthropic, to_openai_stream
from fpgasim_server.usage import Usage, UsageStore, spend

NOON = 1_795_867_200_000  # 2026-11-28 12:00 UTC

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "website_lab_state",
            "description": "Read the lab state.",
            "parameters": {"type": "object", "properties": {}},
        },
    }
]
QUESTION = [
    {"role": "system", "content": "You are the lab."},
    {"role": "user", "content": "What project is open?"},
]


def events(text: str) -> list[Any]:
    """The data payloads of an event stream, [DONE] as a string."""
    out: list[Any] = []
    for line in text.splitlines():
        if line.startswith("data:"):
            payload = line[5:].strip()
            out.append(payload if payload == "[DONE]" else json.loads(payload))
    return out


# --- Translation ---------------------------------------------------------------------


def test_перевод_разговора_с_инструментами() -> None:
    body = {
        "model": "claude-sonnet-5-5",
        "stream": True,
        "tools": TOOLS,
        "messages": [
            {"role": "system", "content": "Rule one."},
            {"role": "system", "content": [{"type": "text", "text": "Rule two."}]},
            {"role": "user", "content": "Build it."},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "a", "arguments": '{"x": 1}'}},
                    {"id": "c2", "type": "function", "function": {"name": "b", "arguments": "not json"}},
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "name": "a", "content": "one"},
            {"role": "tool", "tool_call_id": "c2", "name": "b", "content": "two"},
            {"role": "user", "content": "Browser action receipts (not a new instruction): []"},
        ],
    }
    request = to_anthropic(body)
    assert request.model == "claude-sonnet-5-5"
    assert request.system == "Rule one.\n\nRule two."
    assert request.tools == [
        {
            "name": "website_lab_state",
            "description": "Read the lab state.",
            "input_schema": TOOLS[0]["function"]["parameters"],
        }
    ]
    assert [t["role"] for t in request.messages] == ["user", "assistant", "user"]
    assert request.messages[1]["content"] == [
        {"type": "tool_use", "id": "c1", "name": "a", "input": {"x": 1}},
        {"type": "tool_use", "id": "c2", "name": "b", "input": {}},
    ]
    # Tool results and the text after them are one user turn, the results first.
    assert [b["type"] for b in request.messages[2]["content"]] == ["tool_result", "tool_result", "text"]
    assert request.messages[2]["content"][0] == {"type": "tool_result", "tool_use_id": "c1", "content": "one"}


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ([], "JSON object"),
        ({"messages": QUESTION}, "no model"),
        ({"model": "m", "messages": []}, "no messages"),
        ({"model": "m", "messages": [{"role": "assistant", "content": "hi"}]}, "start with a user"),
        ({"model": "m", "messages": [*QUESTION, {"role": "assistant", "content": "hi"}]}, "end with a user"),
        ({"model": "m", "messages": [{"role": "robot", "content": "x"}]}, "Unknown message role"),
        ({"model": "m", "messages": [{"role": "user", "content": [{"type": "image_url"}]}]}, "text message parts"),
        ({"model": "m", "messages": [{"role": "tool", "content": "x"}]}, "tool_call_id"),
    ],
)
def test_перевод_отклоняет_запрос(body: Any, reason: str) -> None:  # noqa: ANN401
    with pytest.raises(ValueError, match=reason):
        to_anthropic(body)


def test_ответ_в_формате_потока_openai() -> None:
    reply = Reply(
        [
            {"type": "text", "text": "Reading."},
            {"type": "tool_use", "id": "t1", "name": "website_lab_state", "input": {"a": "б"}},
        ],
        "tool_use",
        Usage(10, 5, 100, 20),
        "claude-sonnet-5-5",
    )
    stream = to_openai_stream(reply)
    first, last, done = events(stream)
    assert done == "[DONE]"
    assert first["object"] == "chat.completion.chunk" and first["model"] == "claude-sonnet-5-5"
    delta = first["choices"][0]["delta"]
    assert delta["content"] == "Reading."
    assert delta["tool_calls"] == [
        {
            "index": 0,
            "id": "t1",
            "type": "function",
            "function": {"name": "website_lab_state", "arguments": '{"a": "б"}'},
        }
    ]
    assert last["choices"][0]["finish_reason"] == "tool_calls"
    assert last["usage"] == {
        "prompt_tokens": 130,
        "completion_tokens": 5,
        "total_tokens": 135,
        "prompt_tokens_details": {"cached_tokens": 100},
    }
    refused = events(to_openai_stream(Reply([], "refusal", Usage(1, 0, 0, 0), "m")))
    assert refused[0]["choices"][0]["delta"]["content"] == "The model declined this request."
    assert refused[1]["choices"][0]["finish_reason"] == "content_filter"


# --- Settings and counts ------------------------------------------------------------------


def test_настройки_llm(tmp_path: Path) -> None:
    assert LlmSettings().principals == () and not LlmSettings().enabled
    config = tmp_path / "config.toml"
    config.write_text('[llm]\nenabled = true\nprincipals = ["key:judges"]\nmodels = ["claude-haiku-5-5"]\n')
    env = {"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "fpgasim-build:x", "FPGASIM_DATA_DIR": str(tmp_path)}
    llm = load_settings(env).llm
    assert llm.enabled and llm.principals == ("key:judges",) and llm.models == ("claude-haiku-5-5",)
    assert llm.key_file == Path("/etc/fpgasim/anthropic-lab.key")
    config.write_text('[llm]\nmodel = "fake"\n')
    assert load_settings(env).llm.model == "fake"
    config.write_text('[llm]\nmodel = "gpt"\n')
    with pytest.raises(ValueError, match="llm.model"):
        load_settings(env)
    config.write_text("[llm]\ncolour = 1\n")
    with pytest.raises(ValueError, match="colour"):
        load_settings(env)


def test_скриптованная_модель_лаборатории() -> None:
    model = FakeLabModel()

    def ask(question: str, *more: dict[str, Any]) -> Reply:
        body = {"model": "claude-haiku-5-5", "messages": [{"role": "user", "content": question}, *more], "tools": TOOLS}
        return model.call(to_anthropic(body))

    state = ask("#state please")
    assert state.content == [{"type": "tool_use", "id": "fake_1", "name": "website_lab_state", "input": {}}]
    assert ask("#bench").content[0]["input"] == {"request": "#state"}
    edit = ask("#edit top.v|1'b0|1'b1")
    assert edit.content[0]["name"] == "website_apply_edit"
    assert edit.content[0]["input"] == {"path": "top.v", "old_text": "1'b0", "new_text": "1'b1"}
    calls = [{"id": "fake_1", "type": "function", "function": {"name": "website_lab_state", "arguments": "{}"}}]
    answer = ask(
        "#state",
        {"role": "assistant", "content": None, "tool_calls": calls},
        {"role": "tool", "tool_call_id": "fake_1", "content": '{"ok": true}'},
    )
    assert answer.content == [{"type": "text", "text": 'Scripted website_lab_state: {"ok": true}'}]
    assert answer.model == "claude-haiku-5-5"


def test_расход_в_долларах(tmp_path: Path) -> None:
    store = UsageStore(tmp_path / "usage.db", lambda: NOON)
    # Sonnet 5.5: $2 input, $10 output, $0.10 cache read, $2.50 cache write per million tokens.
    store.add("key:judges", "claude-sonnet-5-5", Usage(1_000_000, 100_000, 10_000_000, 0))
    assert store.dollars_today("key:judges") == pytest.approx(2.0 + 1.0 + 1.0)
    # A model without a price counts at the highest price of the table (Opus: $25 output).
    store.add("session:ann", "unknown-model", Usage(0, 1_000_000, 0, 0))
    assert store.dollars_today("session:ann") == pytest.approx(25.0)
    assert store.dollars_today() == pytest.approx(29.0)
    assert store.dollars_today("session:bob") == 0.0


# --- The /v1/llm operations ---------------------------------------------------------------


def lab_env(test_root: Path, **llm: Any) -> Env:  # noqa: ANN401
    settings = LlmSettings(**{"principals": ("key:tester",), **llm})
    env = Env(test_root / uuid.uuid4().hex[:12], llm=settings)
    env.service.lab_model = FakeLabModel()
    return env


def payload(messages: list[dict[str, Any]], **body: Any) -> bytes:  # noqa: ANN401
    """The request body as the bytes that are sent: the server estimates a call by their number."""
    request = {"model": "claude-sonnet-5-5", "stream": True, "messages": messages, "tools": TOOLS, **body}
    return json.dumps(request).encode()


def chat(env: Env, messages: list[dict[str, Any]], headers: dict[str, str] | None = None, **body: Any) -> Any:  # noqa: ANN401
    headers = {**(headers or env.auth), "Content-Type": "application/json"}
    return env.client.post("/v1/llm/chat/completions", content=payload(messages, **body), headers=headers)


def reserve_of(messages: list[dict[str, Any]], max_tokens: int = 8000) -> float:
    """What the server reserves for a Sonnet call before it: the body at 3 bytes a token and the longest answer."""
    return spend([("claude-sonnet-5-5", Usage(len(payload(messages)) // 3, max_tokens, 0, 0))])


def test_ход_лаборатории_через_инструмент(test_root: Path) -> None:
    env = lab_env(test_root)
    first = chat(env, QUESTION)
    assert first.status_code == 200, first.text
    assert first.headers["content-type"].startswith("text/event-stream")
    chunk, end, _ = events(first.text)
    calls = chunk["choices"][0]["delta"]["tool_calls"]
    assert calls[0]["function"]["name"] == "website_lab_state"
    assert end["choices"][0]["finish_reason"] == "tool_calls"
    history = [
        *QUESTION,
        {"role": "assistant", "content": None, "tool_calls": calls},
        {"role": "tool", "tool_call_id": calls[0]["id"], "content": '{"project": "blink3"}'},
    ]
    second = chat(env, history)
    assert second.status_code == 200, second.text
    chunk, end, _ = events(second.text)
    assert chunk["choices"][0]["delta"]["content"] == "Test answer after 1 tool result(s)."
    assert end["choices"][0]["finish_reason"] == "stop"
    # The lab has its own counts: the assistant's limits of the students do not move.
    report = env.service.lab_usage.report(1)
    assert [(r["owner"], r["input"], r["cacheRead"]) for r in report] == [("key:tester", 200, 2000)]
    assert env.service.usage.tokens_today_total() == 0
    line = [r for r in env.log if r.get("op") == "llm"][-1]
    assert line["owner"] == "tester" and line["result"] == "ok"
    assert (line["tokensIn"], line["tokensOut"], line["cacheRead"], line["stopReason"]) == (100, 20, 1000, "end_turn")
    assert "messages" not in line and "What project" not in json.dumps(line, ensure_ascii=False)


def test_лаборатория_только_для_допущенных(test_root: Path) -> None:
    env = lab_env(test_root, principals=("key:judges",))
    refused = chat(env, QUESTION)
    assert refused.status_code == 403
    assert refused.headers["content-type"].startswith("text/plain")
    assert "own AI provider key" in refused.text
    assert env.client.get("/v1/llm/models", headers=env.auth).status_code == 403
    nobody = env.client.post("/v1/llm/chat/completions", json={})
    assert nobody.status_code == 401 and nobody.text.startswith("Sign in or add your own AI provider key")
    info = env.client.get("/v1/info", headers=env.auth).json()
    assert info["llm"] == {"enabled": True, "allowed": False}


def test_список_моделей_и_сведения(test_root: Path) -> None:
    env = lab_env(test_root)
    models = env.client.get("/v1/llm/models", headers=env.auth)
    assert models.status_code == 200
    assert [m["id"] for m in models.json()["data"]] == ["claude-sonnet-5-5", "claude-haiku-5-5"]
    assert env.client.get("/v1/info", headers=env.auth).json()["llm"] == {"enabled": True, "allowed": True}


def test_отказы_лаборатории(test_root: Path) -> None:
    env = lab_env(test_root, dollars_per_day=reserve_of(QUESTION) + 0.0007)
    other = chat(env, QUESTION, model="gpt-4o")
    assert other.status_code == 400 and "claude-sonnet-5-5, claude-haiku-5-5" in other.text
    broken = env.client.post(
        "/v1/llm/chat/completions", content=b"{", headers={**env.auth, "Content-Type": "application/json"}
    )
    assert broken.status_code == 400
    failed = chat(env, [{"role": "user", "content": "#fail"}])
    assert failed.status_code == 502 and "did not answer" in failed.text
    # The fake model's call costs $0.0005 at Sonnet prices (100 input, 20 output, 1000 cache read). The limit is
    # the estimate of a call and $0.0007 (decision 249): after the first call $0.0005 and the estimate fit, after
    # the second $0.0010 and the estimate do not.
    assert chat(env, QUESTION).status_code == 200
    assert chat(env, QUESTION).status_code == 200
    spent = chat(env, QUESTION)
    assert spent.status_code == 429 and "00:00 UTC" in spent.text
    env.service.lab_model = None
    off = chat(env, QUESTION)
    assert off.status_code == 503 and "off" in off.text


def test_расход_вызова_лаборатории_по_исходам(test_root: Path) -> None:
    """Decision 232: an error answer is free, a call that may have been paid counts at its estimate."""
    env = lab_env(test_root)
    usage = env.service.lab_usage
    assert chat(env, [{"role": "user", "content": "#fail"}]).status_code == 502
    assert usage.dollars_today("key:tester") == 0.0
    assert chat(env, [{"role": "user", "content": "#fail #paid"}]).status_code == 502
    # At least the most the model may answer: 8,000 output tokens at $10 a million.
    assert usage.dollars_today("key:tester") > 0.08
    spent = usage.dollars_today("key:tester")
    assert chat(env, QUESTION).status_code == 200
    assert usage.dollars_today("key:tester") == pytest.approx(spent + 0.0005)

    def broken(*_: object) -> int:
        raise sqlite3.OperationalError("database or disk is full")

    # Without the record of the estimate the model is not called.
    called: list[int] = []
    real = env.service.lab_model.call  # type: ignore[union-attr]
    env.service.lab_model.call = lambda request: called.append(1) or real(request)  # type: ignore[union-attr,method-assign,func-returns-value]
    env.service.lab_usage.reserve = broken  # type: ignore[method-assign]
    refused = chat(env, QUESTION)
    assert refused.status_code == 502 and "spend record" in refused.text
    assert called == [] and usage.dollars_today("key:tester") == pytest.approx(spent + 0.0005)


def test_доля_адреса_внутри_ключа(test_root: Path) -> None:
    """Decision 240: one address does not spend a shared key for the others; an account has no such share."""
    # The share is the estimate of a call and $0.0007: two calls of $0.0005 fit, the third does not (decision 249).
    share = reserve_of(QUESTION) + 0.0007
    env = lab_env(test_root, dollars_per_day_per_address=share, principals=("key:tester", "session:author"))
    first = {**env.auth, "X-Real-IP": "203.0.113.7"}
    second = {**env.auth, "X-Real-IP": "203.0.113.8"}
    assert chat(env, QUESTION, first).status_code == 200  # $0.0005 a call
    assert chat(env, [{"role": "user", "content": "#fail"}], first).status_code == 502  # free
    assert chat(env, QUESTION, first).status_code == 200
    spent = chat(env, QUESTION, first)
    assert spent.status_code == 429 and "Your share" in spent.text
    assert chat(env, QUESTION, second).status_code == 200
    assert "203.0.113" not in json.dumps(env.log)
    # A call that may have been paid stays counted at its estimate.
    assert chat(env, [{"role": "user", "content": "#fail #paid"}], second).status_code == 502
    assert chat(env, QUESTION, second).status_code == 429
    session = env.login("author", env.add_user("author"))
    for _ in range(3):
        assert chat(env, QUESTION, {**session, "X-Real-IP": "203.0.113.7"}).status_code == 200
    clock = env.service.accounts.clock
    env.service.accounts.clock = lambda: clock() + 24 * 3600 * 1000
    assert chat(env, QUESTION, first).status_code == 200
    assert env.service.lab_visitors.calls == {}


LIMIT_TEXT = {
    "dollars_per_day": "The daily limit of the lab's model is spent",
    "dollars_per_day_total": "out of its daily budget",
    "dollars_per_day_per_address": "Your share",
}


@pytest.mark.parametrize("limit", list(LIMIT_TEXT))
def test_дневной_лимит_лаборатории_считает_оценку_запроса(test_root: Path, limit: str) -> None:
    """Decision 249: a request is refused when the spend and its own estimate are over a day limit."""
    estimate = reserve_of(QUESTION)
    address = {"X-Real-IP": "203.0.113.7"}

    def seed(env: Env, dollars: float) -> None:
        tokens = Usage(round(dollars * 1e6 / 2), 0, 0, 0)  # Sonnet input: $2 a million
        if limit == "dollars_per_day":
            env.service.lab_usage.add("key:tester", "claude-sonnet-5-5", tokens)
        elif limit == "dollars_per_day_total":
            env.service.lab_usage.add("session:other", "claude-sonnet-5-5", tokens)
        else:
            env.service.lab_visitors.add(guest_owner("203.0.113.7"), dollars)

    def refused(env: Env) -> None:
        before = env.service.lab_usage.dollars_today()
        response = chat(env, QUESTION, {**env.auth, **address})
        assert response.status_code == 429 and LIMIT_TEXT[limit] in response.text, response.text
        assert env.service.lab_usage.dollars_today() == before  # nothing reserved, nothing counted

    # The first request of the day whose estimate alone is over the limit.
    refused(lab_env(test_root, **{limit: estimate - 0.0001}))
    # One cent is left of the limit; the estimate (8 cents and the body) does not fit into it.
    env = lab_env(test_root, **{limit: 0.50})
    seed(env, 0.49)
    refused(env)
    # The estimate is exactly the limit: served.
    exact = lab_env(test_root, **{limit: estimate})
    assert chat(exact, QUESTION, {**exact.auth, **address}).status_code == 200
    # Spent, and the estimate fits into what is left: served.
    fits = lab_env(test_root, **{limit: 0.50})
    seed(fits, 0.50 - estimate - 0.0001)
    assert chat(fits, QUESTION, {**fits.auth, **address}).status_code == 200


def test_лимиты_лаборатории_по_умолчанию_и_оценка(test_root: Path) -> None:
    """The defaults serve an ordinary request; a body near the 2 MB cap is over one address's day by itself."""
    llm = LlmSettings()
    assert 0.08 < reserve_of(QUESTION) < 0.081
    ordinary = spend([("claude-sonnet-5-5", Usage(100_000 // 3, llm.max_tokens, 0, 0))])  # a 100 kB conversation
    assert ordinary < 0.15 < llm.dollars_per_day_per_address
    largest = spend([("claude-sonnet-5-5", Usage(2 * 1024 * 1024 // 3, llm.max_tokens, 0, 0))])
    assert llm.dollars_per_day_per_address < largest < llm.dollars_per_day
    env = lab_env(test_root)
    assert chat(env, QUESTION, {**env.auth, "X-Real-IP": "203.0.113.7"}).status_code == 200


def test_вызовы_одного_адреса_в_полёте(test_root: Path) -> None:
    env = lab_env(test_root)
    name = guest_owner("203.0.113.7")
    env.service.lab_visitors.calls[name] = env.settings.limits.llm_calls_per_address
    assert chat(env, QUESTION, {**env.auth, "X-Real-IP": "203.0.113.7"}).status_code == 429
    assert chat(env, QUESTION, {**env.auth, "X-Real-IP": "203.0.113.8"}).status_code == 200


def test_вызовы_в_полёте(test_root: Path) -> None:
    env = lab_env(test_root)
    env.service.lab_calls["key:tester"] = env.settings.limits.llm_calls_per_owner
    assert chat(env, QUESTION).status_code == 429
    env.service.lab_calls.clear()
    env.service.lab_calls["key:other"] = env.settings.limits.llm_calls_at_once
    busy = chat(env, QUESTION)
    assert busy.status_code == 503 and busy.text == "The lab's model is busy; try again in a minute."
    env.service.lab_calls.clear()
    assert chat(env, QUESTION).status_code == 200
    assert env.service.lab_calls == {}


def test_незаписанный_расход_лаборатории_дописывается_до_проверки_лимита(test_root: Path) -> None:
    """A call whose counts could not be written cost more than its estimate: the next request is checked against the
    cost, not against the estimate that stayed in the record (decision 249)."""
    env = lab_env(test_root, dollars_per_day=2 * reserve_of(QUESTION) + 0.01)
    usage = env.service.lab_usage
    late = usage.reserve("key:tester", "claude-sonnet-5-5", Usage(10, 10, 0, 0))
    spent = (("claude-sonnet-5-5", Usage(0, 20_000, 0, 0)),)  # $0.20
    env.service.unsettled.append((usage, late, "key:tester", spent))
    refused = chat(env, QUESTION)
    assert refused.status_code == 429 and "daily limit" in refused.text
    assert env.service.unsettled == [] and usage.dollars_today("key:tester") == pytest.approx(0.20)
