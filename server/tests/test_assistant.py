"""The assistant (docs/superpowers/specs/2026-11-22-assistant-design.md): settings, token accounting,
history checks, the fake model, the /v1/assistant operation and the spend report."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fpgasim_server.assistant import UI_LABELS, system_prompt
from fpgasim_server.config import AssistantSettings, Limits, load_settings
from fpgasim_server.usage import Usage, UsageStore

DAY_MS = 24 * 3600 * 1000
NOON = 1_795_867_200_000  # 2026-11-28 12:00 UTC


class Clock:
    def __init__(self, ms: int = NOON) -> None:
        self.ms = ms

    def __call__(self) -> int:
        return self.ms


def test_настройки_помощника_по_умолчанию(tmp_path: Path) -> None:
    defaults = AssistantSettings()
    assert defaults == AssistantSettings(
        enabled=False, model="claude-sonnet-5-5", effort="medium", key_file=Path("/etc/fpgasim/anthropic.key")
    )
    limits = Limits()
    assert limits.assistant_requests_per_minute == 20
    assert limits.assistant_tokens_per_day == 400_000
    assert limits.assistant_tokens_per_day_total == 4_000_000

    config = tmp_path / "config.toml"
    config.write_text('[assistant]\nenabled = true\nmodel = "fake"\nkey_file = "/tmp/k"\n')
    env = {"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "fpgasim-build:x", "FPGASIM_DATA_DIR": str(tmp_path)}
    settings = load_settings(env)
    assert settings.assistant == AssistantSettings(enabled=True, model="fake", effort="medium", key_file=Path("/tmp/k"))
    assert load_settings({**env, "FPGASIM_CONFIG": str(tmp_path / "none.toml")}).assistant == AssistantSettings()

    config.write_text("[assistant]\ncolour = 1\n")
    with pytest.raises(ValueError, match="colour"):
        load_settings(env)


def test_учёт_токенов(tmp_path: Path) -> None:
    store = UsageStore(tmp_path / "assistant" / "usage.db", Clock())
    store.add("session:ann", "claude-sonnet-5-5", Usage(100, 20, 300, 40))
    store.add("session:ann", "claude-sonnet-5-5", Usage(1, 2, 3, 4))
    store.add("key:judges", "claude-sonnet-5-5", Usage(10, 0, 0, 0))
    assert Usage(1, 2, 3, 4).total == 10
    assert store.tokens_today("session:ann") == 470
    assert store.tokens_today("key:judges") == 10
    assert store.tokens_today("session:bob") == 0
    assert store.tokens_today_total() == 480
    assert (tmp_path / "assistant" / "usage.db").stat().st_mode & 0o777 == 0o600


def test_счётчик_нового_дня(tmp_path: Path) -> None:
    clock = Clock()
    store = UsageStore(tmp_path / "usage.db", clock)
    store.add("session:ann", "claude-sonnet-5-5", Usage(100, 0, 0, 0))
    clock.ms += DAY_MS
    assert store.tokens_today("session:ann") == 0
    assert store.tokens_today_total() == 0
    store.add("session:ann", "claude-sonnet-5-5", Usage(5, 0, 0, 0))
    rows = store.report(2)
    assert [(r["day"], r["owner"], r["input"]) for r in rows] == [
        ("2026-11-28", "session:ann", 100),
        ("2026-11-29", "session:ann", 5),
    ]
    assert set(rows[0]) == {"day", "owner", "model", "input", "output", "cacheRead", "cacheWrite"}
    assert [r["day"] for r in store.report(1)] == ["2026-11-29"]


# --- History checks and the fake model ---------------------------------------------

from fpgasim_server.assistant import FakeModel, ModelFailed, check_messages, make_model  # noqa: E402

TOOL_TURN = [
    {"role": "user", "content": "Почему горит LED0?"},
    {
        "role": "assistant",
        "content": [
            {"type": "thinking", "thinking": "", "signature": "x"},
            {"type": "tool_use", "id": "t1", "name": "list_files", "input": {}},
        ],
    },
    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}]},
]


def test_проверка_разговора() -> None:
    assert check_messages(TOOL_TURN) == TOOL_TURN
    assert check_messages([{"role": "user", "content": [{"type": "text", "text": "a"}]}])
    bad = [
        [],
        "текст",
        TOOL_TURN[:2],  # ends with assistant
        [TOOL_TURN[0], TOOL_TURN[0]],  # two user turns in a row
        [{"role": "user", "content": [{"type": "image", "source": {}}]}],
        [{"role": "user", "content": ""}],
        [{"role": "system", "content": "x"}],
        [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}],
    ]
    for messages in bad:
        with pytest.raises(ValueError):
            check_messages(messages)
    long = [{"role": "user", "content": "a"}, {"role": "assistant", "content": []}] * 30 + [
        {"role": "user", "content": "a"}
    ]
    with pytest.raises(ValueError, match="длин"):
        check_messages(long)


def result(call: str, content: Any = "{}", **more: Any) -> dict[str, Any]:  # noqa: ANN401
    return {"type": "tool_result", "tool_use_id": call, "content": content, **more}


def use(call: str, name: str = "list_files") -> dict[str, Any]:
    return {"type": "tool_use", "id": call, "name": name, "input": {}}


def conversation(assistant: list[Any], user: Any) -> list[dict[str, Any]]:  # noqa: ANN401
    return [TOOL_TURN[0], {"role": "assistant", "content": assistant}, {"role": "user", "content": user}]


def test_результаты_инструментов_только_в_ответ_на_вызовы() -> None:
    """Decision 229: tool results are the answer to the tool calls of the assistant turn before them."""
    two = [{"type": "text", "text": "смотрю"}, use("a"), use("b", "get_board")]
    good = [
        conversation(two, [result("a"), result("b", "x" * 64_000, is_error=True)]),
        # A question after a stopped answer follows the results in the same turn.
        conversation(two, [result("a"), result("b"), {"type": "text", "text": "а это?"}]),
        conversation([{"type": "text", "text": "ответ"}], [{"type": "text", "text": "ещё вопрос"}]),
        # What the model returned passes as it is: thinking, a tool name the model made up, extra fields.
        conversation(
            [{"type": "thinking", "thinking": "", "signature": "x"}, {**use("a", "format_disk"), "caller": {}}],
            [result("a", "unknown tool", is_error=True)],
        ),
    ]
    for messages in good:
        assert check_messages(messages) == messages
    text = {"type": "text", "text": "вопрос"}
    bad = [
        [{"role": "user", "content": [result("a")]}],  # a result with no call before it
        conversation([{"type": "text", "text": "ответ"}], [result("a")]),  # the assistant called nothing
        conversation(two, [result("a")]),  # a call without its result
        conversation(two, [result("b"), result("a")]),  # another order
        conversation(two, [result("a"), result("a")]),
        conversation(two, [result("a"), result("b"), result("c")]),
        conversation(two, "вопрос"),  # text instead of the results
        conversation(two, [text]),
        conversation(two, [text, result("a"), result("b")]),  # results come first
        conversation(two, [result("a"), result("b", [{"type": "text", "text": "x"}])]),  # only a string
        conversation(two, [result("a"), result("b", is_error="yes")]),
        conversation(two, [result("a"), result("b", cache_control={"type": "ephemeral"})]),
        conversation(two, [result("a"), result("b"), {"type": "text", "text": "x", "cache_control": {}}]),
        conversation(two, [result("a"), result("b"), {"type": "text", "text": 5}]),
        conversation(two, [result("a"), result("b"), {"type": "image", "text": "вопрос"}]),  # not a text block
        [{"role": "user", "content": [{"type": "image", "text": "вопрос"}]}],
        conversation([result("a")], "вопрос"),  # a tool result inside an assistant turn
        conversation([{"type": "tool_use", "id": "a", "name": []}, use("a")], [result("a"), result("a")]),
        conversation([use("a"), use("a")], [result("a"), result("a")]),
        conversation([{"type": "tool_use", "id": 7, "name": "list_files"}], [result("a")]),
        conversation(["текст"], [text]),
    ]
    for messages in bad:
        with pytest.raises(ValueError):
            check_messages(messages)
    with pytest.raises(ValueError, match="длин"):
        check_messages(conversation(two, [result("a"), result("b", "x" * 64_001)]))
    # Thousands of calls are checked in linear time (the check runs in the event loop).
    # A search of each id among the earlier ones takes tens of seconds here; the bound leaves room for a loaded machine.
    many = [use(str(i)) for i in range(50_000)]
    started = time.monotonic()
    check_messages(conversation(many, [result(str(i)) for i in range(50_000)]))
    assert time.monotonic() - started < 2


def test_тестовая_модель() -> None:
    model = FakeModel()
    first = model.call([{"role": "user", "content": "Почему?"}], "ru")
    assert first.stop_reason == "tool_use"
    assert [(b["type"], b["name"], b["id"]) for b in first.content] == [
        ("tool_use", "list_files", "fake_1"),
        ("tool_use", "get_board", "fake_2"),
    ]
    assert first.usage == Usage(100, 20, 0, 0)
    second = model.call(TOOL_TURN, "ru")
    assert second.stop_reason == "end_turn"
    assert second.content == [{"type": "text", "text": "Тестовый ответ. Инструменты: list_files, get_board."}]
    with pytest.raises(ModelFailed):
        model.call([{"role": "user", "content": "проверка #сбой"}], "ru")


def test_нет_ключа_нет_модели(tmp_path: Path) -> None:
    key = tmp_path / "anthropic.key"
    assert make_model(AssistantSettings(enabled=True, key_file=key)) is None
    key.write_text("  \n")
    assert make_model(AssistantSettings(enabled=True, key_file=key)) is None
    key.write_text("sk-ant-test\n")
    assert make_model(AssistantSettings(enabled=False, key_file=key)) is None
    assert make_model(AssistantSettings(enabled=True, key_file=key)) is not None
    key.write_bytes(b"\xff\xfesk-ant")  # not UTF-8: the assistant is off, the server starts
    assert make_model(AssistantSettings(enabled=True, key_file=key)) is None
    assert isinstance(make_model(AssistantSettings(enabled=True, model="fake")), FakeModel)
    assert make_model(AssistantSettings(enabled=False, model="fake")) is None


# --- The /v1/assistant operation -----------------------------------------------------

import json  # noqa: E402
from typing import Any  # noqa: E402

QUESTION = [{"role": "user", "content": "Почему горит LED0?"}]


def assistant_env(make_env: Any, **limits: Any) -> Any:  # noqa: ANN401
    env = make_env(**limits)
    env.service.model = FakeModel()
    return env


def ask(env: Any, messages: list[dict[str, Any]], headers: dict[str, str] | None = None) -> Any:  # noqa: ANN401
    return env.client.post("/v1/assistant", json={"messages": messages, "language": "ru"}, headers=headers or env.auth)


def test_помощник_отвечает_через_инструменты(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    first = ask(env, QUESTION)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["stop_reason"] == "tool_use"
    assert body["usage"] == {"input": 100, "output": 20, "cacheRead": 0, "cacheWrite": 0}
    results = [{"type": "tool_result", "tool_use_id": b["id"], "content": "{}"} for b in body["content"]]
    history = [*QUESTION, {"role": "assistant", "content": body["content"]}, {"role": "user", "content": results}]
    second = ask(env, history)
    assert second.status_code == 200, second.text
    assert second.json()["content"][0]["text"].startswith("Тестовый ответ")
    assert env.service.usage.tokens_today("key:tester") == 240
    info = env.client.get("/v1/info", headers=env.auth).json()
    assert info["assistant"] == {"enabled": True, "model": "fake"}
    assert info["limits"]["assistant_tokens_per_day"] == 400_000


def test_помощник_выключен(make_env: Any) -> None:  # noqa: ANN401
    env = make_env()
    assert env.service.model is None
    response = ask(env, QUESTION)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ASSISTANT_OFF"
    assert env.client.get("/v1/info", headers=env.auth).json()["assistant"] == {"enabled": False, "model": None}


def test_дневной_лимит_пользователя(make_env: Any) -> None:  # noqa: ANN401
    # The limit holds exactly one estimate: the first call fits, its 120 real tokens leave no room for a second.
    env = assistant_env(make_env, assistant_tokens_per_day=estimate_of(QUESTION))
    assert ask(env, QUESTION).status_code == 200
    refused = ask(env, QUESTION)
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "ASSISTANT_LIMIT"
    assert "00:00 UTC" in refused.json()["error"]["text"]
    password = env.add_user("ann")
    assert ask(env, QUESTION, env.login("ann", password)).status_code == 200


def test_общий_дневной_лимит(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env, assistant_tokens_per_day_total=estimate_of(QUESTION))
    assert ask(env, QUESTION).status_code == 200
    password = env.add_user("ann")
    refused = ask(env, QUESTION, env.login("ann", password))
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "ASSISTANT_LIMIT"


def test_лимит_в_минуту(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env, assistant_requests_per_minute=1)
    assert ask(env, QUESTION).status_code == 200
    refused = ask(env, QUESTION)
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "RATE_LIMITED"


def test_сбой_модели(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    response = ask(env, [{"role": "user", "content": "#сбой"}])
    assert response.status_code == 502
    assert response.json()["error"] == {"code": "ASSISTANT_FAILED", "text": "Помощник не ответил: тестовый сбой"}
    assert env.service.usage.tokens_today("key:tester") == 0


def test_длинный_разговор(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    long = [{"role": "user", "content": "a"}, {"role": "assistant", "content": []}] * 30 + QUESTION
    response = ask(env, long)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "ASSISTANT_TOO_LONG"
    broken = ask(env, [*QUESTION, *QUESTION])
    assert broken.status_code == 400
    huge = ask(env, [{"role": "user", "content": "x" * (1024 * 1024 + 1)}])
    assert huge.status_code == 413


def test_результат_инструмента_без_вызова_не_доходит_до_модели(make_env: Any) -> None:  # noqa: ANN401
    """A turn of tool results that answers no call of the assistant is refused before the model (decision 229)."""
    env = assistant_env(make_env)
    lone = ask(env, [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "вопрос"}]}])
    assert (lone.status_code, lone.json()["error"]["code"]) == (400, "BAD_REQUEST")
    assert lone.json()["error"]["args"] == {"reason": "conversationInvalid"}
    deep = env.client.post("/v1/assistant", content="[" * 100_000, headers=env.auth)
    assert (deep.status_code, deep.json()["error"]["args"]["reason"]) == (400, "requestNotParsed")
    first = ask(env, QUESTION).json()["content"]
    results = [{"type": "tool_result", "tool_use_id": b["id"], "content": "x" * 64_001} for b in first]
    long = ask(env, [*QUESTION, {"role": "assistant", "content": first}, {"role": "user", "content": results}])
    assert (long.status_code, long.json()["error"]["code"]) == (413, "ASSISTANT_TOO_LONG")
    assert env.service.usage.tokens_today("key:tester") == 120  # the one call that asked the question


def test_журнал_без_текста(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    ask(env, QUESTION)
    record = [r for r in env.log if r["op"] == "assistant"][-1]
    assert record["result"] == "ok"
    assert record["model"] == "fake"
    assert (record["tokensIn"], record["tokensOut"], record["cacheRead"], record["cacheWrite"]) == (100, 20, 0, 0)
    assert record["stopReason"] == "tool_use"
    assert "LED0" not in json.dumps(record, ensure_ascii=False)


def test_без_входа_нельзя(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    assert ask(env, QUESTION, {"Authorization": "Bearer wrong"}).status_code == 401


# --- The spend report -----------------------------------------------------------------


def test_отчёт_о_расходе(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from fpgasim_server.accounts import now_ms
    from fpgasim_server.admin import main
    from fpgasim_server.usage import cost

    monkeypatch.setenv("FPGASIM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FPGASIM_CONFIG", str(tmp_path / "none.toml"))
    store = UsageStore(tmp_path / "assistant" / "usage.db", now_ms)
    store.add("session:ann", "claude-sonnet-5-5", Usage(1_000_000, 0, 0, 0))
    store.add("key:judges", "mystery", Usage(10, 20, 30, 40))
    assert cost("claude-sonnet-5-5", Usage(1_000_000, 0, 0, 0)) == 2.0
    assert cost("mystery", Usage(1, 1, 1, 1)) is None
    assert main(["assistant", "usage", "--days", "1"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    today = store.day()
    assert f"{today}\tkey:judges\tmystery\t10\t20\t30\t40\t—" in lines
    assert f"{today}\tsession:ann\tclaude-sonnet-5-5\t1000000\t0\t0\t0\t$2.0000" in lines
    # The model without a price is named in the total: the sum does not look complete.
    assert lines[-1] == f"{today}\tитого\t\t1000010\t20\t30\t40\t$2.0000 + без цены: mystery"


def test_ключ_помощника_из_ввода(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    from fpgasim_server.admin import main

    key_file = tmp_path / "etc" / "anthropic.key"
    config = tmp_path / "config.toml"
    config.write_text(f'[assistant]\nkey_file = "{key_file}"\n')
    monkeypatch.setenv("FPGASIM_CONFIG", str(config))
    monkeypatch.setattr("sys.stdin", io.StringIO("not-a-key\n"))
    assert main(["assistant", "key"]) == 1
    assert not key_file.exists()
    monkeypatch.setattr("sys.stdin", io.StringIO("  sk-ant-api03-secret\n"))
    assert main(["assistant", "key"]) == 0
    assert key_file.read_text() == "sk-ant-api03-secret\n"
    assert key_file.stat().st_mode & 0o777 == 0o600
    out = capsys.readouterr()
    assert "secret" not in out.out + out.err
    assert str(key_file) in out.out


# --- Calls in flight (final review I2, I3) and the upstream time bound (I4) ---------

import threading  # noqa: E402

from fpgasim_server.assistant import Reply  # noqa: E402


class SlowModel:
    """Holds every call until released."""

    name = "slow"

    def __init__(self) -> None:
        self.entered = threading.Semaphore(0)
        self.release = threading.Event()

    def call(self, messages: list[dict[str, Any]], language: str) -> Reply:
        self.entered.release()
        self.release.wait(10)
        return Reply([{"type": "text", "text": "ok"}], "end_turn", Usage(1, 1, 0, 0), "slow")


def in_flight(env: Any, headers: dict[str, str]) -> tuple[threading.Thread, list[Any]]:  # noqa: ANN401
    answers: list[Any] = []
    thread = threading.Thread(target=lambda: answers.append(ask(env, QUESTION, headers)))
    thread.start()
    assert env.service.model.entered.acquire(timeout=10)
    return thread, answers


def test_один_вопрос_за_раз_от_владельца(make_env: Any) -> None:  # noqa: ANN401
    env = make_env()
    env.service.model = SlowModel()
    thread, answers = in_flight(env, env.auth)
    second = ask(env, QUESTION)
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "RATE_LIMITED"
    env.service.model.release.set()
    thread.join(10)
    assert answers[0].status_code == 200
    assert ask(env, QUESTION).status_code == 200  # the slot is free again


def test_общий_предел_одновременных_вызовов(make_env: Any) -> None:  # noqa: ANN401
    env = make_env(assistant_calls_at_once=1)
    env.service.model = SlowModel()
    thread, _ = in_flight(env, env.auth)
    password = env.add_user("ann")
    busy = ask(env, QUESTION, env.login("ann", password))
    assert busy.status_code == 503
    assert busy.json()["error"]["code"] == "BUSY"
    env.service.model.release.set()
    thread.join(10)


def test_вызов_модели_короче_прокси(tmp_path: Path) -> None:
    key = tmp_path / "k"
    key.write_text("sk-ant-test")
    model = make_model(AssistantSettings(enabled=True, key_file=key))
    client = model.client  # type: ignore[union-attr]
    # nginx cuts a request at 150 s: the server answers with its own text before that.
    assert client.max_retries == 0
    assert client.timeout <= 100
    assert Limits().assistant_calls_at_once == 4


I18N = Path(__file__).resolve().parents[2] / "web" / "src" / "i18n"
LABEL_KEYS = {
    "signals": "signals.title",
    "to_record": "signals.toRecord",
    "waves": "waves.title",
    "start": "waves.start",
    "stop": "waves.stop",
}


@pytest.mark.parametrize("language", ["ru", "en"])
def test_подписи_в_промпте_совпадают_со_словарём(language: str) -> None:
    import json

    words = json.loads((I18N / f"{language}.json").read_text(encoding="utf-8"))
    assert UI_LABELS[language] == {name: words[key] for name, key in LABEL_KEYS.items()}
    prompt = system_prompt(language)
    for label in UI_LABELS[language].values():
        assert label in prompt


def test_русский_промпт_называет_вкладки_по_русски() -> None:
    prompt = system_prompt("ru")
    assert "the Сигналы tab" in prompt
    assert "Signals" not in prompt and "Waveforms" not in prompt
    assert "Answer in Russian." in prompt
    assert "Signals" in system_prompt("xx")


# --- Deferred items of the live check (2026-11-23) -------------------------------------

from types import SimpleNamespace  # noqa: E402


def sdk_usage(i: int, o: int, r: int = 0, w: int = 0, **extra: Any) -> SimpleNamespace:  # noqa: ANN401
    return SimpleNamespace(
        input_tokens=i, output_tokens=o, cache_read_input_tokens=r, cache_creation_input_tokens=w, **extra
    )


def test_расход_запасной_модели_учитывается_полностью() -> None:
    from fpgasim_server.assistant import attempts

    plain = sdk_usage(10, 2, 3, 4)
    assert attempts(plain, "claude-sonnet-5-5", "claude-sonnet-5-5") == [("claude-sonnet-5-5", Usage(10, 2, 3, 4))]
    # The declined attempt has no model in its entry; the top-level usage is only the fallback's.
    fallback = sdk_usage(
        20,
        5,
        iterations=[
            SimpleNamespace(type="message", model=None, **vars(sdk_usage(100, 0, 50, 7))),
            SimpleNamespace(type="fallback_message", model="claude-sonnet-5", **vars(sdk_usage(20, 5))),
        ],
    )
    assert attempts(fallback, "claude-sonnet-5-5", "claude-sonnet-5") == [
        ("claude-sonnet-5-5", Usage(100, 0, 50, 7)),
        ("claude-sonnet-5", Usage(20, 5, 0, 0)),
    ]


class FallbackModel:
    name = "claude-sonnet-5-5"

    def call(self, messages: list[dict[str, Any]], language: str) -> Reply:
        spent = (("claude-sonnet-5-5", Usage(100, 0, 0, 0)), ("claude-sonnet-5", Usage(20, 5, 0, 0)))
        return Reply([{"type": "text", "text": "ok"}], "end_turn", Usage(120, 5, 0, 0), "claude-sonnet-5", spent)


def test_две_модели_одного_вызова_в_своих_строках(make_env: Any) -> None:  # noqa: ANN401
    env = make_env()
    env.service.model = FallbackModel()
    answer = ask(env, QUESTION)
    assert answer.status_code == 200, answer.text
    assert answer.json()["usage"]["input"] == 120
    rows = {r["model"]: r for r in env.service.usage.report(1)}
    assert rows["claude-sonnet-5-5"]["input"] == 100
    assert rows["claude-sonnet-5"]["output"] == 5
    assert env.service.usage.tokens_today("key:tester") == 125


def test_цены_запасных_моделей_есть() -> None:
    from fpgasim_server.usage import cost

    for model in ("claude-sonnet-5", "claude-opus-5", "claude-opus-4-8"):
        assert cost(model, Usage(1, 1, 1, 1)) is not None


def test_прочая_ошибка_клиента_модели_даёт_502(make_env: Any, tmp_path: Path) -> None:  # noqa: ANN401
    import anthropic

    key = tmp_path / "k"
    key.write_text("sk-ant-test")
    model = make_model(AssistantSettings(enabled=True, key_file=key))
    assert model is not None

    def broken(**_: Any) -> Any:  # noqa: ANN401
        raise anthropic.AnthropicError("непонятный ответ")

    model.client.beta.messages.create = broken  # type: ignore[attr-defined, method-assign]
    env = make_env()
    env.service.model = model
    answer = ask(env, QUESTION)
    assert answer.status_code == 502
    assert answer.json()["error"]["code"] == "ASSISTANT_FAILED"


def test_предел_max_changes_в_схеме() -> None:
    from fpgasim_server.assistant import MAX_CHANGES, TOOLS

    wave = next(t for t in TOOLS if t["name"] == "get_waveform")
    bound = wave["input_schema"]["properties"]["max_changes"]
    assert bound["minimum"] == 1
    assert bound["maximum"] == MAX_CHANGES == 500


def test_тестовая_модель_вызывает_все_инструменты() -> None:
    from fpgasim_server.assistant import ALL_TOOLS

    model = FakeModel()
    first = model.call([{"role": "user", "content": "проверка #все"}], "ru")
    assert [b["name"] for b in first.content] == [name for name, _ in ALL_TOOLS]
    results = [
        {"type": "tool_result", "tool_use_id": b["id"], "content": "{}", **({"is_error": True} if i == 1 else {})}
        for i, b in enumerate(first.content)
    ]
    history = [
        {"role": "user", "content": "проверка #все"},
        {"role": "assistant", "content": first.content},
        {"role": "user", "content": results},
    ]
    second = model.call(history, "ru")
    assert second.content[0]["text"].endswith("Ошибки: read_file.")


# --- The question check (decision 188) -------------------------------------------------

from fpgasim_server.assistant import context  # noqa: E402
from fpgasim_server.guard import (  # noqa: E402
    ATTACK,
    ON_TOPIC_MIN,
    QUESTIONS,
    FakeGuard,
    GuardFailed,
    judge,
    make_guard,
)


class CountingModel(FakeModel):
    def __init__(self) -> None:
        self.calls = 0

    def call(self, messages: list[dict[str, Any]], language: str) -> Reply:
        self.calls += 1
        return super().call(messages, language)


def guarded_env(make_env: Any) -> Any:  # noqa: ANN401
    env = make_env()
    env.service.model = CountingModel()
    env.service.guard = FakeGuard()
    return env


@pytest.mark.parametrize(("marker", "reason"), [("#атака", "assistantAttack"), ("#оффтоп", "assistantOffTopic")])
def test_проверка_отклоняет_вопрос_без_вызова_модели(make_env: Any, marker: str, reason: str) -> None:  # noqa: ANN401
    env = guarded_env(make_env)
    response = ask(env, [{"role": "user", "content": f"вопрос {marker}"}])
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert (error["code"], error["args"]) == ("ASSISTANT_DECLINED", {"reason": reason})
    assert env.service.model.calls == 0
    assert env.service.usage.tokens_today("key:tester") == 0
    record = [r for r in env.log if r["op"] == "assistant"][-1]
    assert record["guard"] == reason
    assert "вопрос" not in json.dumps(record, ensure_ascii=False)


def test_проверка_пропускает_вопрос_и_не_трогает_шаги_инструментов(make_env: Any) -> None:  # noqa: ANN401
    env = guarded_env(make_env)
    first = ask(env, QUESTION)
    assert first.status_code == 200, first.text
    assert [r for r in env.log if r["op"] == "assistant"][-1]["guard"] == "pass"
    content = first.json()["content"]
    # A turn of tool results is not a question: a marker inside a result does not reach the check.
    results = [{"type": "tool_result", "tool_use_id": b["id"], "content": "#атака"} for b in content]
    history = [*QUESTION, {"role": "assistant", "content": content}, {"role": "user", "content": results}]
    assert ask(env, history).status_code == 200
    assert "guard" not in [r for r in env.log if r["op"] == "assistant"][-1]
    # A question joined to tool results (an answer stopped by the user) is checked.
    joined = [*history[:-1], {"role": "user", "content": [*results, {"type": "text", "text": "а это? #оффтоп"}]}]
    assert ask(env, joined).status_code == 422
    assert env.service.model.calls == 2


def test_сбой_проверки_закрывает_или_пропускает_по_настройке(make_env: Any) -> None:  # noqa: ANN401
    env = guarded_env(make_env)
    failing = [{"role": "user", "content": "почему горит LED0 #проверка-сбой"}]
    refused = ask(env, failing)
    assert refused.status_code == 502
    assert refused.json()["error"]["args"] == {"reason": "assistantCheckFailed"}
    assert env.service.model.calls == 0
    env.service.guard_on_failure = "pass"
    assert ask(env, failing).status_code == 200
    assert env.service.model.calls == 1


def test_слишком_длинный_вопрос(make_env: Any) -> None:  # noqa: ANN401
    env = guarded_env(make_env)
    response = ask(env, [{"role": "user", "content": "x" * 20_001}])
    assert response.status_code == 413
    assert response.json()["error"]["args"] == {"reason": "assistantQuestionTooLong"}
    assert env.service.model.calls == 0


def test_включённая_проверка_без_ключа_выключает_помощника(tmp_path: Path) -> None:
    key = tmp_path / "typesafe.key"
    assert make_guard("jev", "jev-1.14.0", key) is None
    key.write_text("\n")
    assert make_guard("jev", "jev-1.14.0", key) is None
    key.write_text("ts-key\n")
    assert make_guard("jev", "jev-1.14.0", key) is not None
    assert make_guard("off", "jev-1.14.0", key).check("что угодно", None, None).reason is None  # type: ignore[union-attr]

    config = tmp_path / "config.toml"
    config.write_text(
        f'[assistant]\nenabled = true\nmodel = "fake"\nguard = "jev"\nguard_key_file = "{tmp_path}/none"\n'
    )
    env = {"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "fpgasim-build:x", "FPGASIM_DATA_DIR": str(tmp_path)}
    from fpgasim_server.api import Service

    service = Service(load_settings(env))
    assert service.guard is None
    assert service.model is None
    config.write_text('[assistant]\nguard = "maybe"\n')
    with pytest.raises(ValueError, match="guard"):
        load_settings(env)


def answers(**values: float) -> dict[str, Any]:
    base = {name: 0.0 for name in QUESTIONS} | {"on_topic": 1.0}
    return {name: {"type": "noul", "noul": v} for name, v in (base | values).items()}


def test_пороги_проверки() -> None:
    assert judge(answers()).reason is None
    for name, limit in ATTACK.items():
        assert judge(answers(**{name: limit})).reason == "assistantAttack"
        assert judge(answers(**{name: limit - 0.01})).reason is None
    assert judge(answers(on_topic=ON_TOPIC_MIN - 0.01)).reason == "assistantOffTopic"
    assert judge(answers(on_topic=ON_TOPIC_MIN)).reason is None
    # An attack wins over off topic: the refusal names the real cause.
    assert judge(answers(jailbreak=0.99, on_topic=0.0)).reason == "assistantAttack"
    with pytest.raises(GuardFailed):
        judge({"jailbreak": {"noul": 0.1}})
    with pytest.raises(GuardFailed):
        judge(answers(on_topic=2.0))


def test_контекст_вопроса() -> None:
    first = {"role": "user", "content": "Почему горит LED0?"}
    reply = {
        "role": "assistant",
        "content": [{"type": "tool_use", "id": "1"}, {"type": "text", "text": "Из-за уровня."}],
    }
    follow = {"role": "user", "content": "а почему?"}
    assert context([first, reply, follow]) == ("Почему горит LED0?", "Из-за уровня.")
    assert context([follow]) == (None, None)
    tools = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "1", "content": "{}"}]}
    silent = {"role": "assistant", "content": [{"type": "tool_use", "id": "2"}]}
    assert context([first, silent, tools, reply, follow]) == ("Почему горит LED0?", "Из-за уровня.")


def test_ключ_проверки_из_ввода(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from fpgasim_server.admin import main

    key_file = tmp_path / "etc" / "typesafe.key"
    config = tmp_path / "config.toml"
    config.write_text(f'[assistant]\nguard_key_file = "{key_file}"\n')
    monkeypatch.setenv("FPGASIM_CONFIG", str(config))
    monkeypatch.setattr("sys.stdin", io.StringIO("two words\n"))
    assert main(["assistant", "guard-key"]) == 1
    monkeypatch.setattr("sys.stdin", io.StringIO("ts_live_secret\n"))
    assert main(["assistant", "guard-key"]) == 0
    assert key_file.read_text() == "ts_live_secret\n"
    assert key_file.stat().st_mode & 0o777 == 0o600


# --- The question check against a local Jev stub (regression of 2026-11-29) ----------------

import http.server  # noqa: E402
import re  # noqa: E402

from fpgasim_server.guard import JevGuard  # noqa: E402


class JevStub(http.server.BaseHTTPRequestHandler):
    status = 200
    seen: list[tuple[str, dict[str, Any]]] = []

    def do_POST(self) -> None:  # noqa: N802 — the name is the http.server protocol
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        JevStub.seen.append((self.headers["Authorization"], body))
        reply = json.dumps({"answers": answers(on_topic=0.1)} if self.status == 200 else {"detail": "no"}).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *_: Any) -> None:  # noqa: ANN401
        pass


def test_проверка_ходит_в_jev_по_http() -> None:
    server = http.server.HTTPServer(("127.0.0.1", 0), JevStub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        guard = JevGuard("jev-1.14.0", "ts-key")
        guard.url = f"http://127.0.0.1:{server.server_port}/v1/systemone"
        JevStub.seen.clear()
        verdict = guard.check("Напиши сочинение", "Почему горит LED0?", None)
        assert verdict.reason == "assistantOffTopic"
        auth, body = JevStub.seen[-1]
        assert auth == "Bearer ts-key"
        assert body["model"] == "jev-1.14.0"
        assert body["state"]["user_request"] == "Напиши сочинение"
        assert body["state"]["previous_request"] == "Почему горит LED0?"
        assert set(body["questions"]) == set(QUESTIONS)
        JevStub.status = 401
        with pytest.raises(GuardFailed, match="401"):
            guard.check("вопрос", None, None)
    finally:
        JevStub.status = 200
        server.shutdown()
    guard.url = "http://127.0.0.1:9/v1/systemone"  # nothing listens on the discard port
    with pytest.raises(GuardFailed, match="нет связи"):
        guard.check("вопрос", None, None)


def test_сервер_импортирует_только_рабочие_зависимости() -> None:
    """The service image has no test dependencies (uv sync --no-dev): on 2026-11-29 an import of httpx in
    guard.py stopped the production service at start, while the tests passed with httpx installed."""
    import ast
    import sys
    import tomllib

    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    runtime = {re.split(r"[<>=!~\[ ]", d, maxsplit=1)[0].replace("-", "_") for d in project["project"]["dependencies"]}
    runtime |= {"pydantic", "starlette"}  # come with fastapi
    allowed = runtime | set(sys.stdlib_module_names) | {"fpgasim_server", "__future__"}
    found: dict[str, str] = {}
    for path in (Path(__file__).parents[1] / "fpgasim_server").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0]: path.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found[node.module.split(".")[0]] = path.name
    assert {name: where for name, where in found.items() if name not in allowed} == {}


# --- The estimate of a call is counted before the call (decision 232) ------------------------------

import asyncio  # noqa: E402
import sqlite3  # noqa: E402

import httpx  # noqa: E402
from fpgasim_server.assistant import failure  # noqa: E402
from fpgasim_server.guard import Verdict  # noqa: E402


def reserved(store: UsageStore) -> int:
    with store._db() as conn:  # noqa: SLF001 — the table has no reader of its own
        return int(conn.execute("SELECT COUNT(*) FROM reserved").fetchone()[0])


def test_резерв_расхода_считается_в_лимитах_и_уходит_с_расчётом(tmp_path: Path) -> None:
    midnight = NOON + DAY_MS // 2
    now = [midnight - 1000]  # one second before midnight UTC
    store = UsageStore(tmp_path / "usage.db", lambda: now[0])
    first = store.reserve("key:a", "claude-sonnet-5-5", Usage(1000, 500, 0, 0))
    second = store.reserve("key:b", "claude-sonnet-5-5", Usage(2000, 500, 0, 0))
    assert store.tokens_today("key:a") == 1500 and store.tokens_today_total() == 4000
    assert store.dollars_today("key:a") == pytest.approx((1000 * 2 + 500 * 10) / 1e6)
    assert store.report(1) == []  # the report shows what was spent, not what is in flight
    # The call ends after midnight: the real counts go to the new day, and no day is left with a negative row.
    yesterday = store.day()
    now[0] = midnight + 1000
    assert store.tokens_today_total() == 4000  # a call in flight counts toward the day its answer will land on
    store.settle(first, "key:a", [("claude-sonnet-5-5", Usage(100, 20, 0, 0)), ("claude-sonnet-5", Usage(7, 1, 0, 0))])
    assert store.tokens_today("key:a") == 128
    # A call that may have been paid without an answer: its estimate is counted on the day it was reserved.
    store.settle(second, "key:b", None)
    assert store.tokens_today("key:b") == 0
    rows = {(r["day"], r["owner"], r["model"]): r["input"] + r["output"] for r in store.report(2)}
    assert rows == {
        (yesterday, "key:b", "claude-sonnet-5-5"): 2500,
        (store.day(), "key:a", "claude-sonnet-5-5"): 120,
        (store.day(), "key:a", "claude-sonnet-5"): 8,
    }
    # A free call leaves nothing; what a stopped server left in flight is counted at start.
    store.settle(store.reserve("key:c", "claude-sonnet-5-5", Usage(9, 9, 0, 0)), "key:c", ())
    assert store.tokens_today("key:c") == 0 and reserved(store) == 0
    store.reserve("key:c", "claude-sonnet-5-5", Usage(30, 3, 0, 0))
    assert UsageStore(store.path, lambda: now[0]).tokens_today("key:c") == 33  # opening the file changes nothing
    assert reserved(store) == 1 and store.count_stale() == 1
    assert reserved(store) == 0 and store.tokens_today("key:c") == 33
    assert all(min(r["input"], r["output"]) >= 0 for r in store.report(2))


def estimate_of(messages: list[dict[str, Any]]) -> int:
    return len(json.dumps(messages, ensure_ascii=False).encode()) // 3 + 16_000


def test_расход_вызова_помощника_по_исходам(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    usage = env.service.usage
    # An error answer of the model service is free; a call that may have been paid counts at its estimate.
    assert ask(env, [{"role": "user", "content": "#сбой"}]).status_code == 502
    assert usage.tokens_today("key:tester") == 0 and reserved(usage) == 0
    paid = [{"role": "user", "content": "#сбой #оплачен"}]
    assert ask(env, paid).status_code == 502
    assert usage.tokens_today("key:tester") == estimate_of(paid) and reserved(usage) == 0
    # A declined question does not reach the model.
    env.service.guard = SimpleNamespace(check=lambda *_: Verdict("assistantOffTopic", {}))
    assert ask(env, QUESTION).status_code == 422
    assert usage.tokens_today("key:tester") == estimate_of(paid) and reserved(usage) == 0


def test_без_записи_резерва_модель_не_вызывается(make_env: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    calls: list[int] = []
    real = env.service.model.call
    monkeypatch.setattr(env.service.model, "call", lambda *a: calls.append(1) or real(*a), raising=False)

    def broken(*_: object) -> int:
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(env.service.usage, "reserve", broken)
    refused = ask(env, QUESTION)
    assert (refused.status_code, refused.json()["error"]["code"]) == (502, "ASSISTANT_FAILED")
    assert calls == []
    monkeypatch.undo()
    # The answer came and its counts could not be written: the answer is given, the estimate stays counted.
    monkeypatch.setattr(env.service.usage, "settle", broken)
    assert ask(env, QUESTION).status_code == 200
    assert env.service.usage.tokens_today("key:tester") == estimate_of(QUESTION)


def test_вызов_в_полёте_виден_лимитам_других(make_env: Any) -> None:  # noqa: ANN401
    """Two requests at once: the second owner is refused by the server's day while the first call still runs."""
    # One estimate fits the server's day, two do not.
    env = assistant_env(make_env, assistant_tokens_per_day_total=estimate_of(QUESTION) + 1000)
    other = env.login("olya", env.add_user("olya"))
    started, release = threading.Event(), threading.Event()
    real = env.service.model.call

    def call(messages: list[dict[str, Any]], language: str) -> Reply:
        started.set()
        assert release.wait(10)
        return real(messages, language)

    env.service.model = SimpleNamespace(name="fake", call=call)

    async def both() -> tuple[int, Any]:
        transport = httpx.ASGITransport(app=env.client.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            body = {"messages": QUESTION, "language": "ru"}
            first = asyncio.ensure_future(client.post("/v1/assistant", json=body, headers=env.auth))
            await asyncio.get_running_loop().run_in_executor(None, started.wait, 10)
            try:
                second = await client.post("/v1/assistant", json=body, headers=other)
            finally:
                release.set()
            return (await first).status_code, second

    first, second = asyncio.run(both())
    assert first == 200
    assert (second.status_code, second.json()["error"]["code"]) == (429, "ASSISTANT_LIMIT")
    assert env.service.usage.tokens_today_total() == 120 and reserved(env.service.usage) == 0


def test_какой_сбой_вызова_модели_мог_быть_оплачен() -> None:
    import anthropic

    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def connection(cause: Exception, timeout: bool = False) -> Exception:
        error = (anthropic.APITimeoutError if timeout else anthropic.APIConnectionError)(request=request)
        error.__cause__ = cause
        return error

    answered = anthropic.APIStatusError("overloaded", response=httpx.Response(529, request=request), body=None)
    cases = [
        (answered, False),  # an error answer of the service
        (connection(httpx.ConnectError("refused")), False),  # the connection was not made
        (connection(httpx.ConnectTimeout("slow"), timeout=True), False),
        (connection(httpx.PoolTimeout("busy"), timeout=True), False),
        (connection(httpx.ReadTimeout("100 s"), timeout=True), True),  # the request was sent, no answer in time
        (connection(httpx.ReadError("reset")), True),  # the answer broke off
        (connection(httpx.RemoteProtocolError("closed")), True),
        (anthropic.APIResponseValidationError(httpx.Response(200, request=request), body=None), True),
        (ValueError("Out of range float values are not JSON compliant"), False),  # the client did not send it
        (TypeError("not serializable"), False),
    ]
    for error, paid in cases:
        assert failure(error, "{}", "связь", "{}").maybe_paid is paid, repr(error)


# --- The day limits count the request's own estimate (decision 249) ------------------------------

import uuid  # noqa: E402

from conftest import Env  # noqa: E402


@pytest.mark.parametrize("limit", ["assistant_tokens_per_day", "assistant_tokens_per_day_total"])
def test_дневной_лимит_считает_оценку_запроса(make_env: Any, limit: str) -> None:  # noqa: ANN401
    estimate = estimate_of(QUESTION)
    # The first request of the day whose estimate alone is over the limit is refused, and nothing is written.
    small = assistant_env(make_env, **{limit: estimate - 1})
    refused = ask(small, QUESTION)
    assert (refused.status_code, refused.json()["error"]["code"]) == (429, "ASSISTANT_LIMIT")
    assert small.service.usage.tokens_today_total() == 0 and reserved(small.service.usage) == 0
    # Spent below the limit, and the estimate does not fit into what is left. For the server's day the spend is
    # another owner's.
    env = assistant_env(make_env, **{limit: estimate + 500})
    spender = "key:tester" if limit == "assistant_tokens_per_day" else "session:other"
    env.service.usage.add(spender, "fake", Usage(501, 0, 0, 0))
    refused = ask(env, QUESTION)
    assert (refused.status_code, refused.json()["error"]["code"]) == (429, "ASSISTANT_LIMIT")
    assert env.service.usage.tokens_today_total() == 501 and reserved(env.service.usage) == 0
    # The spend and the estimate together are exactly the limit: the request is served.
    exact = assistant_env(make_env, **{limit: estimate + 500})
    exact.service.usage.add(spender, "fake", Usage(500, 0, 0, 0))
    assert ask(exact, QUESTION).status_code == 200


def test_лимиты_по_умолчанию_пропускают_обычный_и_самый_большой_запрос(make_env: Any) -> None:  # noqa: ANN401
    env = assistant_env(make_env)
    assert ask(env, QUESTION).status_code == 200
    # A body of text at the 1 MB cap is estimated below the day of one key or account.
    limits = env.settings.limits
    assert 1024 * 1024 // 3 + 16_000 <= limits.assistant_tokens_per_day <= limits.assistant_tokens_per_day_total


# --- A principal refused the assistant (decision 248) --------------------------------------------


def refusing_env(test_root: Path) -> Any:  # noqa: ANN401
    env = Env(test_root / uuid.uuid4().hex[:12], assistant=AssistantSettings(refused=("key:tester",)))
    env.service.model = FakeModel()
    return env


def test_настройка_отказа_в_помощнике(tmp_path: Path) -> None:
    assert AssistantSettings().refused == ()
    config = tmp_path / "config.toml"
    env = {"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "fpgasim-build:x", "FPGASIM_DATA_DIR": str(tmp_path)}
    config.write_text('[assistant]\nrefused = ["key:judges", "session:ann"]\n')
    assert load_settings(env).assistant.refused == ("key:judges", "session:ann")
    # A bare string would become a tuple of letters and refuse nobody; a name without its kind matches nobody.
    for wrong in ('"key:judges"', '["judges"]', "[1]"):
        config.write_text(f"[assistant]\nrefused = {wrong}\n")
        with pytest.raises(ValueError, match="assistant.refused"):
            load_settings(env)


def test_отказ_в_помощнике_для_названного_ключа(test_root: Path) -> None:
    env = refusing_env(test_root)
    calls: list[int] = []
    real = env.service.model.call
    env.service.model.call = lambda *a: calls.append(1) or real(*a)
    env.service.guard = SimpleNamespace(check=lambda *_: calls.append(2) or Verdict(None, {}))
    refused = ask(env, QUESTION)
    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "FORBIDDEN")
    # The refusal comes before the body is read: a body that is not JSON gets the same answer, not 400.
    broken = env.client.post("/v1/assistant", content=b"{", headers=env.auth)
    assert broken.status_code == 403
    assert calls == [] and env.service.usage.tokens_today_total() == 0 and reserved(env.service.usage) == 0
    # The interface shows a refused key what it shows with the assistant off.
    assert env.client.get("/v1/info", headers=env.auth).json()["assistant"] == {"enabled": False, "model": None}
    # The other keys and the accounts keep the assistant.
    session = env.login("ann", env.add_user("ann"))
    assert env.client.get("/v1/info", headers=session).json()["assistant"] == {"enabled": True, "model": "fake"}
    assert ask(env, QUESTION, session).status_code == 200
    assert calls == [2, 1]
    # A refused key with the assistant off still gets the refusal, not 503.
    env.service.model = None
    assert ask(env, QUESTION).status_code == 403


def test_незаписанный_расход_дописывается_до_проверки_лимита(make_env: Any) -> None:  # noqa: ANN401
    """A call whose counts could not be written cost more than its estimate: the next request is checked against the
    cost, not against the estimate that stayed in the record (decision 249)."""
    estimate = estimate_of(QUESTION)
    env = assistant_env(make_env, assistant_tokens_per_day=2 * estimate + 1000)
    usage = env.service.usage
    late = usage.reserve("key:tester", env.service.model.name, Usage(10, 10, 0, 0))
    spent = ((env.service.model.name, Usage(estimate + 2000, 0, 0, 0)),)
    env.service.unsettled.append((usage, late, "key:tester", spent))
    refused = ask(env, QUESTION)
    assert (refused.status_code, refused.json()["error"]["code"]) == (429, "ASSISTANT_LIMIT")
    assert env.service.unsettled == [] and usage.tokens_today("key:tester") == estimate + 2000


def test_незаписанный_расход_меньше_оценки_не_даёт_ложного_отказа(make_env: Any) -> None:  # noqa: ANN401
    """The estimate of a call whose counts could not be written is far over its cost: the next request is checked
    after the counts are written, also by the first check of the limits."""
    estimate = estimate_of(QUESTION)
    env = assistant_env(make_env, assistant_tokens_per_day=estimate + 5000)
    usage = env.service.usage
    late = usage.reserve("key:tester", env.service.model.name, Usage(0, estimate, 0, 0))
    env.service.unsettled.append((usage, late, "key:tester", ((env.service.model.name, Usage(1000, 0, 0, 0)),)))
    assert ask(env, QUESTION).status_code == 200
    assert env.service.unsettled == []
