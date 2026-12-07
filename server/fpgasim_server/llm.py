"""The agent lab's model relay /v1/llm (decisions 211, 216).

The browser runtime of the agentic web (third_party/agentic-web/runtime/llm.js) speaks the OpenAI Chat
Completions format: POST <router>/chat/completions with stream: true. The server translates the request into
one call of the Anthropic Messages API, with the prompt cache, the effort and thinking off, and returns the
reply as an OpenAI server-sent event stream in one piece. Thinking stays off because the OpenAI format has no
place for thinking blocks: a history without them is accepted (checked on the live key, 2026-12-07).
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, NamedTuple, Protocol

from .assistant import FALLBACK_BETA, ModelFailed, Reply, attempts
from .config import LlmSettings
from .usage import Usage

MAX_MESSAGES = 300
MAX_TOOLS = 64

# Thinking off: Sonnet 5.5 rejects "disabled" and takes "between_tools"; the other models take "disabled".
THINKING_OFF: dict[str, dict[str, str]] = {"claude-sonnet-5-5": {"type": "between_tools"}}
# The models with a server-side refusal fallback ("default" picks it by the refusal category).
WITH_FALLBACK = frozenset({"claude-sonnet-5-5", "claude-opus-5-5"})

FINISH = {"end_turn": "stop", "stop_sequence": "stop", "tool_use": "tool_calls", "max_tokens": "length"}


class LabRequest(NamedTuple):
    """One translated request: the model, the system prompt and the Messages API turns and tools."""

    model: str
    system: str
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]


class LabModel(Protocol):
    name: str

    def call(self, request: LabRequest) -> Reply: ...


def text_of(content: Any) -> str:  # noqa: ANN401 — OpenAI content: a string, a list of parts or null
    """The text of an OpenAI message content."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if not isinstance(part, dict) or part.get("type") != "text" or not isinstance(part.get("text"), str):
                raise ValueError("Only text message parts are supported")
            parts.append(part["text"])
        return "\n".join(parts)
    raise ValueError("Message content must be a string or a list of text parts")


def tool_input(arguments: Any) -> dict[str, Any]:  # noqa: ANN401
    """The arguments of an OpenAI tool call as a Messages API tool input."""
    if isinstance(arguments, dict):
        return arguments
    if not arguments:
        return {}
    try:
        value = json.loads(arguments)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def to_anthropic(body: Any) -> LabRequest:  # noqa: ANN401 — the parsed JSON body
    """Translate an OpenAI chat completion request. ValueError carries an English reason for the visitor."""
    if not isinstance(body, dict):
        raise ValueError("The request body must be a JSON object")
    model = body.get("model")
    if not isinstance(model, str) or not model:
        raise ValueError("The request has no model")
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("The request has no messages")
    if len(messages) > MAX_MESSAGES:
        raise ValueError(f"The conversation is longer than {MAX_MESSAGES} messages")
    system: list[str] = []
    turns: list[dict[str, Any]] = []

    def add(role: str, blocks: list[dict[str, Any]]) -> None:
        # The Messages API wants alternating roles: consecutive turns of one role become one turn.
        if not blocks:
            return
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"].extend(blocks)
        else:
            turns.append({"role": role, "content": blocks})

    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("Each message must be an object")
        role = message.get("role")
        if role in ("system", "developer"):
            if text := text_of(message.get("content")).strip():
                system.append(text)
        elif role == "user":
            text = text_of(message.get("content"))
            add("user", [{"type": "text", "text": text}] if text.strip() else [])
        elif role == "assistant":
            blocks: list[dict[str, Any]] = []
            if (text := text_of(message.get("content"))).strip():
                blocks.append({"type": "text", "text": text})
            for call in message.get("tool_calls") or []:
                function = call.get("function") if isinstance(call, dict) else None
                if not isinstance(function, dict) or not isinstance(call.get("id"), str):
                    raise ValueError("A tool call has no id or function")
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": call["id"],
                        "name": str(function.get("name", "")),
                        "input": tool_input(function.get("arguments")),
                    }
                )
            add("assistant", blocks)
        elif role == "tool":
            call_id = message.get("tool_call_id")
            if not isinstance(call_id, str):
                raise ValueError("A tool result has no tool_call_id")
            add("user", [{"type": "tool_result", "tool_use_id": call_id, "content": text_of(message.get("content"))}])
        else:
            raise ValueError(f"Unknown message role: {role!r}")
    if not turns or turns[0]["role"] != "user":
        raise ValueError("The conversation must start with a user message")
    if turns[-1]["role"] != "user":
        raise ValueError("The conversation must end with a user message or tool results")
    tools = []
    for tool in body.get("tools") or []:
        function = tool.get("function") if isinstance(tool, dict) else None
        if not isinstance(function, dict) or not isinstance(function.get("name"), str):
            raise ValueError("A tool has no function name")
        parameters = function.get("parameters")
        tools.append(
            {
                "name": function["name"],
                "description": str(function.get("description", "")),
                "input_schema": parameters if isinstance(parameters, dict) else {"type": "object", "properties": {}},
            }
        )
    if len(tools) > MAX_TOOLS:
        raise ValueError(f"More than {MAX_TOOLS} tools")
    return LabRequest(model, "\n\n".join(system), turns, tools)


def to_openai_stream(reply: Reply) -> str:
    """The reply as an OpenAI chat completion event stream: one delta, the finish reason and the usage."""
    texts = [str(b.get("text", "")) for b in reply.content if b.get("type") == "text"]
    calls = [
        {
            "index": i,
            "id": b["id"],
            "type": "function",
            "function": {"name": b["name"], "arguments": json.dumps(b.get("input", {}), ensure_ascii=False)},
        }
        for i, b in enumerate(b for b in reply.content if b.get("type") == "tool_use")
    ]
    text = "".join(texts)
    finish = FINISH.get(reply.stop_reason, "stop")
    if reply.stop_reason == "refusal":
        finish = "content_filter"
        text = text or "The model declined this request."
    delta: dict[str, Any] = {"role": "assistant", "content": text}
    if calls:
        delta["tool_calls"] = calls
    head = {"id": f"chatcmpl-{uuid.uuid4().hex}", "object": "chat.completion.chunk", "created": int(time.time())}
    head["model"] = reply.model
    u = reply.usage
    prompt = u.input + u.cache_read + u.cache_write
    usage = {
        "prompt_tokens": prompt,
        "completion_tokens": u.output,
        "total_tokens": prompt + u.output,
        "prompt_tokens_details": {"cached_tokens": u.cache_read},
    }
    chunks = [
        {**head, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
        {**head, "choices": [{"index": 0, "delta": {}, "finish_reason": finish}], "usage": usage},
    ]
    return "".join(f"data: {json.dumps(c, ensure_ascii=False)}\n\n" for c in chunks) + "data: [DONE]\n\n"


class FakeLabModel:
    """The scripted model of the tests (decision 177 style): no key, no network, no cost.

    A question calls the first tool with no arguments; tool results get a text answer that counts them;
    "#fail" in a question is a failure of the model service. The reply names the requested model, as the real
    service does, so that the counts use its price.

    Markers in the newest user text that has one script the lab's end-to-end test (decision 219); each runs one
    tool, then answers with the start of its result:
    "#state" calls website_lab_state; "#bench" asks the agent bench with the request "#state";
    "#edit <path>|<old>|<new>" calls website_apply_edit.
    """

    name = "fake"

    @staticmethod
    def scripted(request: LabRequest) -> tuple[str, dict[str, Any]] | None:
        texts = [
            str(b.get("text", ""))
            for turn in request.messages
            if turn["role"] == "user"
            for b in turn["content"]
            if b.get("type") == "text"
        ]
        first = next((t for t in reversed(texts) if any(m in t for m in ("#state", "#bench", "#edit "))), "")
        if "#state" in first:
            return "website_lab_state", {}
        if "#bench" in first:
            return "bench", {"request": "#state"}
        if "#edit " in first:
            path, _, rest = first.split("#edit ", 1)[1].partition("|")
            old, _, new = rest.partition("|")
            return "website_apply_edit", {"path": path.strip(), "old_text": old, "new_text": new.strip()}
        return None

    def call(self, request: LabRequest) -> Reply:
        last = request.messages[-1]["content"]
        usage = Usage(100, 20, 1000, 0)
        results = [b for b in last if b.get("type") == "tool_result"]
        question = " ".join(str(b.get("text", "")) for b in last if b.get("type") == "text")
        if "#fail" in question:
            raise ModelFailed("test failure")
        script = self.scripted(request)
        if script is not None:
            if not results:
                call = [{"type": "tool_use", "id": "fake_1", "name": script[0], "input": script[1]}]
                return Reply(call, "tool_use", usage, request.model)
            text = f"Scripted {script[0]}: {str(results[0].get('content', ''))[:300]}"
            return Reply([{"type": "text", "text": text}], "end_turn", usage, request.model)
        if not results and request.tools:
            tool = request.tools[0]["name"]
            call = [{"type": "tool_use", "id": "fake_1", "name": tool, "input": {}}]
            return Reply(call, "tool_use", usage, request.model)
        text = f"Test answer after {len(results)} tool result(s)."
        return Reply([{"type": "text", "text": text}], "end_turn", usage, request.model)


class AnthropicLabModel:
    """Claude through the Messages API with the lab's key (decision 216)."""

    name = "anthropic"

    def __init__(self, settings: LlmSettings, key: str) -> None:
        import anthropic  # the package loads only when the relay is on

        self.settings = settings
        self.anthropic = anthropic
        # nginx cuts a request at 150 s: one attempt of at most 100 s lets the server answer with its own text.
        self.client = anthropic.Anthropic(api_key=key, timeout=100, max_retries=0)

    def call(self, request: LabRequest) -> Reply:
        errors = self.anthropic
        extra: dict[str, Any] = {}
        if request.model in WITH_FALLBACK:
            extra = {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        try:
            response = self.client.beta.messages.create(
                model=request.model,
                max_tokens=self.settings.max_tokens,
                system=request.system or "You are a helpful agent.",
                tools=request.tools,  # type: ignore[arg-type]
                messages=request.messages,  # type: ignore[arg-type]
                thinking=THINKING_OFF.get(request.model, {"type": "disabled"}),  # type: ignore[arg-type]
                output_config={"effort": self.settings.effort},  # type: ignore[typeddict-item]
                cache_control={"type": "ephemeral"},
                **extra,
            )
        except errors.APIStatusError as e:
            raise ModelFailed(f"the model service answered {e.status_code}") from e
        except errors.APIConnectionError as e:
            raise ModelFailed("no connection to the model service") from e
        except errors.AnthropicError as e:
            raise ModelFailed(f"model client error: {type(e).__name__}") from e
        spent = attempts(response.usage, request.model, response.model)
        usage = Usage(*(sum(column) for column in zip(*(u for _, u in spent), strict=True)))
        # Thinking blocks (the progress notes of between_tools) have no place in the OpenAI format.
        content = [
            block.model_dump(mode="json", exclude_none=True)
            for block in response.content
            if block.type in ("text", "tool_use")
        ]
        return Reply(
            content, response.stop_reason or "end_turn", usage, response.model, tuple(spent) if len(spent) > 1 else ()
        )


def make_lab_model(settings: LlmSettings) -> LabModel | None:
    """The model in effect; None when the relay is off or has no key."""
    if not settings.enabled:
        return None
    if settings.model == "fake":
        return FakeLabModel()
    try:
        key = settings.key_file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        # A missing or broken key file turns the relay off; it does not stop the server.
        return None
    return AnthropicLabModel(settings, key) if key else None
