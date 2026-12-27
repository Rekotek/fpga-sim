"""Build service (spec section 8): the operations health, info, check, build, testbench, artifacts.

Accounts and sessions (docs/tz-accounts.md, section 3.1): login, logout, password change,
administrator operations on users. Projects on the server (sections 3.2, 3.3): list, sync,
trash, user projects for the administrator; the service process also runs the daily trash cleanup
and the database backup.

Start: uvicorn --factory fpgasim_server.api:create_app
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import hashlib
import hmac
import ipaddress
import json
import secrets
import sqlite3
import sys
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, ValidationError, create_model
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect

from .accounts import (
    LOGIN_RE,
    AccountsError,
    AccountStore,
    LoginGuard,
    check_login,
    check_password,
    hash_password,
    new_password,
    verify_login,
)
from .assistant import MAX_TOKENS, Model, ModelFailed, Reply, check_messages, context, last_text, make_model
from .cache import ARTIFACTS, TB_DUMP, BuildCache, TestbenchStore
from .config import Settings, load_settings
from .diagnostics import Diagnostic, diag, has_errors, load_gowin_primitives, parse_iverilog, parse_verilator
from .guard import MAX_QUESTION, Guard, GuardFailed, Verdict, make_guard
from .jobs import Busy, JobOutcome, JobRunner, TooMany, is_guest
from .keys import KeyStore
from .llm import LabModel, make_lab_model, to_anthropic, to_openai_stream
from .projects import Change, ProjectStore
from .resolve import CONFIG_FILE, DESIGN_EXT, Resolution, bind, resolve, resolve_testbench
from .usage import DAY_MS, Usage, UsageStore, spend

MAX_PATH_BYTES = 1024
MAX_NAME_BYTES = 255  # limit of a file name in the server file system
HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
}
PARSES_AT_ONCE = 2  # project-sized bodies read and parsed at a time (Service.read_body)
# The shape of a project-sized body (structure_bytes): what is not string content is at most the settings file
# (its size limit is the file limit) plus this much for the frame of the file list or of the sync changes.
STRUCTURE_SLACK = 64 * 1024
BODY_SECONDS = 30  # a project-sized body arrives within this time: nginx sends it whole, a slow sender holds a place
MAX_SMALL_BODY = 64 * 1024  # body of login and user operation requests
MAX_ASSISTANT_BODY = 1024 * 1024  # the conversation sent to the assistant (decision 175)
MAX_LLM_BODY = 2 * 1024 * 1024  # one model call of the agent lab (decision 216)
# /v1/llm answers in plain English text: the lab runtime shows the body to the visitor (decision 216).
LLM_TEXTS = {
    "UNAUTHORIZED": "Sign in or add your own AI provider key in the AI model settings.",
    "RATE_LIMITED": "Too many model requests in a minute; wait a moment and send again.",
    "BUSY": "The lab's model is busy; try again in a minute.",
    "INTERNAL": "Internal server error.",
}
MAINTENANCE_SECONDS = 3600  # how often the background task checks whether to clean the trash and back up the database
BAD_CREDENTIALS = "Неверный логин или пароль"
MAX_PASSWORD_QUEUE = 16  # one password check takes about 70 ms
MAX_PASSWORD_QUEUE_PER_ADDRESS = 4
LOGIN_LOCKED = "Слишком много неудачных попыток входа, повторите позже"


class ApiError(Exception):
    def __init__(self, status: int, code: str, text: str, reason: str | None = None, **values: str | int) -> None:
        super().__init__(text)
        self.status = status
        self.code = code
        self.text = text
        # The response field args (decision 183): the interface picks its string by reason and substitutes values.
        self.values: dict[str, str | int] | None = {"reason": reason, **values} if reason else None


class FileIn(BaseModel):
    path: str
    content: str


class BuildOptions(BaseModel):
    visibility: Literal["all", "ports", "selected"] | None = None


class BuildRequest(BaseModel):
    files: list[FileIn]
    config: dict[str, Any] | None = None
    options: BuildOptions = BuildOptions()


class TestbenchRequest(BaseModel):
    __test__ = False  # the name starts with Test, but this is not a pytest suite

    files: list[FileIn]
    config: dict[str, Any] | None = None
    testbench: str


def structure_bytes(body: bytes, limit: int) -> int | None:
    """The bytes of a JSON body that are not string content: what stands outside the strings plus the two quotes
    of each string. None when the quotes alone are more than limit.

    The JSON parser holds the interpreter lock for the whole body, and its time goes with the number of values, not
    with the size: 13 MB of empty files stopped every other request for a fraction of a second, also from a thread.
    A project is a few long strings, so this number bounds the values of a body. Escaped backslashes and escaped
    quotes are removed first, in that order: a run of backslashes loses its pairs, and a backslash left before a
    quote escapes it. The quotes that remain open and close the strings by turns. The content of a file, with any
    number of quotes in it, costs nothing.
    """
    plain = body.replace(b"\\\\", b"").replace(b'\\"', b"")
    quotes = plain.count(b'"')
    if quotes > limit:
        return None
    return quotes + sum(map(len, plain.split(b'"')[::2]))


class BodyNotParsed(Exception):
    """The first error of a body that did not parse (Service.parse_body): its kind, place and text."""

    def __init__(self, kind: str, loc: tuple[int | str, ...], msg: str) -> None:
        super().__init__(msg)
        self.kind, self.loc, self.msg = kind, loc, msg


def bounded_files[R: BaseModel](model: type[R], max_files: int) -> type[R]:
    """The request model that stops reading the file list at the limit: a body of the maximum size can hold
    hundreds of thousands of empty files, and a record for each of them took hundreds of megabytes."""
    return create_model(model.__name__, __base__=model, files=(list[FileIn], Field(max_length=max_files)))


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(Strict):
    login: StrictStr
    password: StrictStr


class PasswordRequest(Strict):
    current: StrictStr
    new: StrictStr


class NewUserRequest(Strict):
    login: StrictStr
    name: StrictStr
    role: StrictStr


class UserChangeRequest(Strict):
    name: StrictStr | None = None
    role: StrictStr | None = None
    enabled: StrictBool | None = None


# A model call is reserved at its request size in bytes divided by this, plus the most the model may answer
# (decision 232). Three bytes a token is on the high side for English and well above for Russian in UTF-8.
BYTES_PER_TOKEN = 3

MAX_REV = 2**53  # a revision is an integer that JSON carries exactly and SQLite accepts
MAX_SYNC_CHANGES = 1000  # changes in one sync request: this many file records a project allows


class SyncMeta(Strict):
    name: StrictStr
    board: StrictStr


class SyncChange(Strict):
    path: StrictStr
    content: StrictStr | None  # null means the file is deleted; the field is required
    baseRev: StrictInt = Field(ge=0, le=MAX_REV)  # noqa: N815 — protocol field name


class SyncRequest(Strict):
    since: StrictInt = Field(ge=0, le=MAX_REV)
    generation: StrictStr | None = Field(default=None, max_length=64)
    meta: SyncMeta | None = None
    changes: list[SyncChange] = Field(max_length=MAX_SYNC_CHANGES)


@dataclasses.dataclass(frozen=True)
class Principal:
    """Who sent the request: an account session, a key (accounts spec section 2.3, docs/tz-accounts.md) or a guest
    without the Authorization header (decision 220)."""

    auth: Literal["session", "key", "guest"]
    owner: str  # login for a session, owner name for a key, address hash for a guest
    session: str | None = None  # SHA-256 of the session token

    @property
    def limit_id(self) -> str:
        """Request counters: a key and an account with the same name are counted separately."""
        return f"{self.auth}:{self.owner}"


def request_address(request: Request) -> str:
    """The visitor's address: X-Real-IP set by nginx (the service listens only on 127.0.0.1), else the peer."""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "")


def address_group(address: str) -> str:
    """What the limits by address count as one visitor: an IPv4 address, or the /64 network of an IPv6 address, which
    one subscriber usually has whole (decisions 220 and 231)."""
    try:
        ip = ipaddress.ip_address(address.strip())
        return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)
    except ValueError:
        return address.strip()[:64]


# The key of guest names (decision 235): made at start and kept only in memory. A bare hash of an IPv4 address is
# undone by hashing all 2^32 addresses; a keyed one is not. The guest counters live in memory too, so a name that
# changes at a restart loses nothing. The service is one process (Dockerfile.api), so every request shares it.
GUEST_KEY = secrets.token_bytes(32)


def guest_owner(address: str) -> str:
    """A guest's name (decisions 220, 235): a keyed hash of the address group. The address is not kept or logged."""
    return hmac.new(GUEST_KEY, address_group(address).encode(), hashlib.sha256).hexdigest()[:16]


class AddressSpend:
    """What each visitor address spent today inside a shared key of the lab (decision 240), in dollars.

    In memory: after a restart the count starts again, and the key's own limit, which is in usage.db, still holds.
    The names are those of guests (keyed hashes), so no address is kept.
    """

    def __init__(self, clock: Callable[[], int]) -> None:
        self.clock = clock
        self._day = 0
        self._spent: dict[str, float] = {}
        self.calls: dict[str, int] = {}  # calls in flight

    def _today(self) -> dict[str, float]:
        day = self.clock() // DAY_MS
        if day != self._day:
            self._day, self._spent = day, {}
        return self._spent

    def dollars(self, name: str) -> float:
        return self._today().get(name, 0.0)

    def add(self, name: str, dollars: float) -> None:
        spent = self._today()
        # A call reserved before midnight and settled after it gives back more than the new day holds.
        spent[name] = max(0.0, spent.get(name, 0.0) + dollars)

    def start(self, name: str, estimate: float) -> None:
        self.calls[name] = self.calls.get(name, 0) + 1
        self.add(name, estimate)

    def end(self, name: str, change: float) -> None:
        """The call is over; change is its real cost less the estimate."""
        self.calls[name] -= 1
        if not self.calls[name]:
            del self.calls[name]
        self.add(name, change)


def error_response(status: int, code: str, text: str, values: dict[str, str | int] | None = None) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "text": text}
    if values:
        error["args"] = values
    return JSONResponse({"error": error}, status_code=status)


def valid_path(path: str) -> bool:
    """A relative path, separator "/", no ".." and no empty parts (spec section 2.1)."""
    try:
        size = len(path.encode("utf-8"))
    except UnicodeEncodeError:
        return False
    if not path or size > MAX_PATH_BYTES or "\\" in path or any(ord(c) < 32 or ord(c) == 127 for c in path):
        return False
    return all(part not in ("", ".", "..") and len(part.encode("utf-8")) <= MAX_NAME_BYTES for part in path.split("/"))


def default_log(record: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(record, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Service:
    """Service state: cache, job queue, keys, request counters."""

    def __init__(self, settings: Settings, log: Callable[[dict[str, Any]], None] = default_log) -> None:
        self.settings = settings
        self.log = log
        self.keys = KeyStore(settings.keys_file)
        # The account database opens first: a schema newer than known stops the start.
        self.accounts = AccountStore(settings.accounts_file, settings.limits.session_days)
        self.projects = ProjectStore(self.accounts, settings.limits)
        # Passwords are checked one at a time: the lock check, the hash computation and the failure record are
        # not interleaved
        # with other attempts, otherwise a batch of simultaneous requests bypasses the attempt limit.
        # The queue to the check is bounded: a flood of login attempts does not hold other login requests longer than
        # a few seconds, the extra ones get 503.
        self.password_lock = asyncio.Lock()
        self.password_waiting = 0
        self._password_by_address: dict[str, int] = {}
        self.login_guard = LoginGuard(
            lambda: self.accounts.clock(),
            settings.limits.login_failures_per_login,
            settings.limits.login_failures_per_address,
            settings.limits.login_window_seconds * 1000,
        )
        self.cache = BuildCache(
            settings.data_dir / "cache", settings.limits.cache_bytes, max_artifact_bytes=settings.limits.max_wasm_bytes
        )
        self.testbenches = TestbenchStore(
            settings.data_dir / "testbench",
            settings.limits.tb_keep_seconds,
            settings.limits.tb_store_bytes,
            settings.limits.tb_vcd_bytes,
        )
        self.runner = JobRunner(settings)
        self.gowin = load_gowin_primitives(settings.share_dir)
        self._recent: dict[str, deque[float]] = {}
        self._swept = time.monotonic()
        # Guest builds and checks that took a job, per UTC day (decisions 220, 234): {"<op>:<owner>": count} of
        # the day in guest_day.
        self.guest_day = ""
        self.guest_jobs: dict[str, int] = {}
        # For the day's summary in the log (decision 244): who came, answers from a ready build, refusals.
        self.guest_seen: set[str] = set()
        self.guest_cached = 0
        self.guest_refused = 0
        self._inflight: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._purged_day: dict[str, str] = {}  # the day (UTC) each daily cleanup last ran without a failure
        # The assistant (decision 175): None when it is off or has no key; tests put a fake model here.
        # The question check (decision 188): None when it is on without a key, and then the assistant is off.
        a = settings.assistant
        self.guard: Guard | None = make_guard(a.guard, a.guard_model, a.guard_key_file)
        self.model: Model | None = make_model(a) if self.guard is not None else None
        self.guard_on_failure = a.guard_on_failure  # "block" or "pass"; tests change it here
        self.usage = UsageStore(settings.data_dir / "assistant" / "usage.db", lambda: self.accounts.clock())
        # Reserved model calls whose end could not be written (decision 232): tried again before the next call.
        self.unsettled: list[tuple[UsageStore, int, str, tuple[tuple[str, Usage], ...] | None]] = []
        self.count_stale(self.usage)
        # The request models with the file list cut at the limit (bounded_files).
        self.project_models: dict[type[BaseModel], type[Any]] = {
            model: bounded_files(model, settings.limits.max_files) for model in (BuildRequest, TestbenchRequest)
        }
        self.parses = asyncio.Semaphore(PARSES_AT_ONCE)
        self.parse_pool = ThreadPoolExecutor(PARSES_AT_ONCE, "parse")
        # The guests' turn (decision 257): their projects are read and resolved fewer at a time than the bodies of
        # everyone, so a key or an account always finds a place to be read.
        self.guest_turns = asyncio.Semaphore(max(1, settings.guest.requests_at_once))
        self.guest_turns_waiting = 0
        self.guest_turns_held: dict[str, int] = {}  # per guest: in the turn and waiting for it
        # Model calls wait on the network for up to 100 s: their own threads keep the shared pool free for
        # logins and builds. Owners with a call in flight: one call each, the daily check sees its result.
        self.assistant_pool = ThreadPoolExecutor(settings.limits.assistant_calls_at_once, "assistant")
        self.assistant_owners: set[str] = set()
        # The agent lab's model relay (decision 216): its own key, counts, threads and calls in flight, so that
        # the lab does not take the assistant's limits from the students.
        self.lab_model: LabModel | None = make_lab_model(settings.llm)
        self.lab_usage = UsageStore(settings.data_dir / "llm" / "usage.db", lambda: self.accounts.clock())
        self.count_stale(self.lab_usage)
        self.lab_pool = ThreadPoolExecutor(settings.limits.llm_calls_at_once, "llm")
        self.lab_calls: dict[str, int] = {}
        self.lab_visitors = AddressSpend(lambda: self.accounts.clock())

    # --- Request checks -------------------------------------------------------------

    def principal(self, request: Request, record: dict[str, Any], guest: bool = False) -> Principal:
        """The Authorization header value is looked up first among sessions, then among keys.

        A failure of the account database does not break key login: the cause goes to the log. guest=True: a request
        without the header is a guest when [guest] is on (decision 220); a header with an unknown value stays 401.
        """
        if guest and self.settings.guest.enabled and "authorization" not in request.headers:
            return Principal("guest", guest_owner(request_address(request)))
        scheme, _, value = request.headers.get("authorization", "").partition(" ")
        value = value.strip()
        if scheme.lower() == "bearer" and value:
            failed = False
            try:
                session = self.accounts.session(value)
            except Exception as e:  # noqa: BLE001
                session = None
                failed = True
                record["accountsError"] = f"{type(e).__name__}: {e}"[:500]
            if session is not None:
                return Principal("session", session.login, session.token_sha256)
            owner = self.keys.owner(value)
            if owner is not None:
                return Principal("key", owner)
            if failed:
                # The value may be a valid session token: a 401 would make the client think
                # the session is over because of a temporary database failure.
                raise ApiError(503, "BUSY", "Сервер занят, повторите позже")
        raise ApiError(401, "UNAUTHORIZED", "Нужен действующий сеанс или ключ: заголовок Authorization: Bearer <метка>")

    def admin(self, principal: Principal) -> None:
        """Operations of accounts spec section 3.4 (docs/tz-accounts.md): only a session with the admin role."""
        user = self.accounts.user(principal.owner) if principal.auth == "session" else None
        if user is None or user["role"] != "admin":
            raise ApiError(403, "FORBIDDEN", "Операция доступна только администратору", reason="adminOnly")

    def rate_limit(self, owner: str, op: str) -> None:
        """At most the set number of requests per minute from one key or account.

        Builds and checks are counted separately: a check runs on every file save (spec section 8.5).
        Login, password and user operations have their own count (accounts spec section 3.6, docs/tz-accounts.md).
        """
        limits = self.settings.limits
        guests = self.settings.guest
        # A testbench takes the job queue like a build: the same limit, its own count.
        limit = {
            "check": limits.checks_per_minute,
            "account": limits.account_requests_per_minute,
            "sync": limits.sync_requests_per_minute,
            "assistant": limits.assistant_requests_per_minute,
            "llm": limits.llm_requests_per_minute,
            "artifacts": limits.artifacts_per_minute,
        }.get(op, limits.builds_per_minute)
        if owner.startswith("guest:"):
            limit = {"check": guests.checks_per_minute, "artifacts": guests.artifacts_per_minute}.get(
                op, guests.builds_per_minute
            )
        now = time.monotonic()
        if now - self._swept >= 60:
            # Counters of owners idle for a minute go: guests are many and come once (decision 220).
            self._swept = now
            for name in [n for n, q in self._recent.items() if not q or now - q[-1] >= 60]:
                del self._recent[name]
        recent = self._recent.setdefault(f"{op}:{owner}", deque())
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= limit:
            raise ApiError(429, "RATE_LIMITED", "Слишком много запросов за минуту, подождите")
        recent.append(now)

    def guest_today(self) -> None:
        day = datetime.now(UTC).strftime("%Y-%m-%d")
        if day != self.guest_day:
            self.guest_summary()
            self.guest_day, self.guest_jobs = day, {}

    def guest_note(self, record: dict[str, Any]) -> None:
        """Counts a finished guest request for the day's summary."""
        self.guest_today()
        self.guest_seen.add(record["owner"])
        self.guest_cached += record["cached"] is True
        self.guest_refused += record["result"] in ("RATE_LIMITED", "BUSY")

    def guest_summary(self) -> None:
        """One log line about the guests of the day (decision 244); a day without guests gives none. The service
        writes it when the day changes and when it stops, so a day with a restart has two lines to add up.
        Builds and checks count as for the day's limit: a guest who joins a running build of another counts too."""
        if self.guest_seen:
            jobs = self.guest_jobs.items()
            self.log(
                {
                    "time": datetime.now(UTC).isoformat(timespec="milliseconds"),
                    "op": "guest-day",
                    "day": self.guest_day,
                    "guests": len(self.guest_seen),
                    "builds": sum(n for name, n in jobs if name.startswith("build:")),
                    "checks": sum(n for name, n in jobs if name.startswith("check:")),
                    "cached": self.guest_cached,
                    "refused": self.guest_refused,
                }
            )
        self.guest_seen, self.guest_cached, self.guest_refused = set(), 0, 0

    def guest_day_check(self, owner: str, op: str = "build") -> None:
        """429 when a guest has used its builds or checks of the UTC day (decisions 220, 234)."""
        self.guest_today()
        guests = self.settings.guest
        limit = guests.checks_per_day if op == "check" else guests.builds_per_day
        if self.guest_jobs.get(f"{op}:{owner}", 0) >= limit:
            what = "Проверки" if op == "check" else "Сборки"
            text = f"{what} без входа на сегодня кончились, войдите или подождите до завтра"
            reason = "guestChecks" if op == "check" else "guestBuilds"
            raise ApiError(429, "RATE_LIMITED", text, reason=reason)

    def guest_day_add(self, owner: str, op: str = "build") -> None:
        self.guest_today()  # a job let in before midnight and ended after it counts in the new day
        key = f"{op}:{owner}"
        self.guest_jobs[key] = self.guest_jobs.get(key, 0) + 1

    @contextlib.asynccontextmanager
    async def password_turn(self, login: str, address: str) -> AsyncIterator[None]:
        """The queue to a password check: one check at a time.

        A locked login or address does not enter the queue. One address takes at most
        MAX_PASSWORD_QUEUE_PER_ADDRESS places of MAX_PASSWORD_QUEUE: it does not take login away from the others.
        """
        if self.login_guard.locked(login, address):
            raise ApiError(429, "LOGIN_LOCKED", LOGIN_LOCKED)
        mine = self._password_by_address.get(address, 0)
        if self.password_waiting >= MAX_PASSWORD_QUEUE or mine >= MAX_PASSWORD_QUEUE_PER_ADDRESS:
            raise ApiError(503, "BUSY", "Сервер занят, повторите позже")
        self.password_waiting += 1
        self._password_by_address[address] = mine + 1
        try:
            async with self.password_lock:
                yield
        finally:
            self.password_waiting -= 1
            left = self._password_by_address[address] - 1
            if left:
                self._password_by_address[address] = left
            else:
                del self._password_by_address[address]

    async def read_small[M: BaseModel](self, request: Request, model: type[M]) -> M:
        """A small JSON body (login, password, users)."""
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_SMALL_BODY:
                raise ApiError(400, "BAD_REQUEST", "Тело запроса слишком велико", reason="bodyTooLarge")
        try:
            return model.model_validate_json(bytes(body or b"{}"))
        except ValidationError as e:
            # The field value does not go into the error text: the field may hold a password.
            first = e.errors()[0]
            where = ".".join(str(p) for p in first["loc"]) or "тело"
            raise ApiError(
                400,
                "BAD_REQUEST",
                f"Запрос не разобран: {where}: {first['type']}",
                reason="requestNotParsed",
                field=where if where not in ("", "тело") else "body",
            ) from None

    async def read_assistant(self, request: Request) -> tuple[list[dict[str, Any]], str]:
        """The conversation and the interface language of an assistant request."""
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_ASSISTANT_BODY:
                raise ApiError(413, "ASSISTANT_TOO_LONG", "Разговор слишком длинный: начните новый")
        try:
            data = json.loads(bytes(body))
        except (ValueError, RecursionError):  # not JSON, or nested too deep for the parser
            raise ApiError(
                400, "BAD_REQUEST", "Запрос не разобран: тело не JSON", reason="requestNotParsed", field="body"
            ) from None
        if not isinstance(data, dict):
            raise ApiError(400, "BAD_REQUEST", "Запрос не разобран: тело", reason="requestNotParsed", field="body")
        language = data.get("language")
        try:
            messages = check_messages(data.get("messages"))
        except ValueError as e:
            code, status = ("ASSISTANT_TOO_LONG", 413) if "длинн" in str(e) else ("BAD_REQUEST", 400)
            raise ApiError(
                status, code, str(e), reason="conversationInvalid" if code == "BAD_REQUEST" else None
            ) from None
        return messages, language if isinstance(language, str) else "ru"

    def assistant_allowed(self, owner: str, estimate: int) -> None:
        """Daily token limits: one key or account, then the whole server (UTC day). The request counts at its
        estimate: what is spent and the estimate together must fit (decision 249)."""
        limits = self.settings.limits
        if (
            self.usage.tokens_today(owner) + estimate > limits.assistant_tokens_per_day
            or self.usage.tokens_today_total() + estimate > limits.assistant_tokens_per_day_total
        ):
            raise ApiError(429, "ASSISTANT_LIMIT", "Дневной лимит помощника исчерпан, он обновится в 00:00 UTC")

    @staticmethod
    def count_stale(store: UsageStore) -> None:
        """Counts the calls a stopped server left in flight (decision 232). A database that cannot be written does not
        stop the server: the reservations stay and stay counted, and the model calls are refused in `reserve`."""
        try:
            store.count_stale()
        except sqlite3.Error as e:
            print(f"usage: reservations of the last run are not counted: {type(e).__name__}", file=sys.stderr)

    def reserve(self, store: UsageStore, owner: str, model: str, estimate: Usage, code: str, text: str) -> int:
        """Writes the estimate of a model call before the call (decision 232). No record means no call: a counter
        that cannot be written would let the daily limits never trip."""
        self.settle_late(store, code, text)
        try:
            return store.reserve(owner, model, estimate)
        except sqlite3.Error:
            raise ApiError(502, code, text) from None

    def settle_late(self, store: UsageStore, code: str, text: str) -> None:
        """Writes the counts of the calls whose write failed (`settle`). It runs before the day limits are read: a
        call that cost more than its estimate is then counted at its cost, not at the estimate (decision 249)."""
        try:
            for late in [u for u in self.unsettled if u[0] is store]:
                store.settle(*late[1:])
                self.unsettled.remove(late)
        except sqlite3.Error:
            raise ApiError(502, code, text) from None

    def settle(
        self,
        store: UsageStore,
        reservation: int,
        owner: str,
        spent: Iterable[tuple[str, Usage]] | None,
        record: dict[str, Any],
    ) -> None:
        """Ends a reserved call (UsageStore.settle). After a failed write the reservation stays and stays counted;
        the write is tried again before the next call."""
        rows = None if spent is None else tuple(spent)
        try:
            store.settle(reservation, owner, rows)
        except Exception as e:  # noqa: BLE001 — the answer of a paid call is not lost to a failed count
            record["usageWrite"] = f"failed: {type(e).__name__}"
            self.unsettled.append((store, reservation, owner, rows))

    async def read_body[M: BaseModel](self, request: Request, max_body: int, model: type[M]) -> M:
        """A project-sized body, read and parsed: not more than PARSES_AT_ONCE requests at a time, parsed in a thread.

        A body of the maximum size takes a noticeable fraction of a second to parse and many times its size in
        memory. On the event loop it would hold every other request. The place is taken before the body is read:
        a request that waits for its turn holds no body, so the bodies in memory do not add up with the number of
        requests. The place is given back when the parsing thread ends, also if the request is dropped meanwhile.
        """
        too_large = ApiError(413, "PROJECT_TOO_LARGE", "Проект больше допустимого размера")
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > max_body:
            raise too_large
        body = bytearray()

        max_structure = self.settings.limits.max_file_bytes + STRUCTURE_SLACK

        def parse() -> M:
            data = bytes(body)
            structure = structure_bytes(data, max_structure)
            if structure is None or structure > max_structure:
                raise ApiError(
                    413, "PROJECT_TOO_LARGE", "В теле запроса слишком много значений для проекта такого размера"
                )
            try:
                return model.model_validate_json(data)
            except ValidationError as e:
                # The first error without the input value: for a list past its limit the value is the whole list.
                first = e.errors(include_input=False, include_context=False, include_url=False)[0]
                raise BodyNotParsed(first["type"], tuple(first["loc"]), first["msg"]) from None

        await self.parses.acquire()
        try:
            async with asyncio.timeout(BODY_SECONDS):
                async for chunk in request.stream():
                    body += chunk
                    if len(body) > max_body:
                        raise too_large
            done = self.parse_pool.submit(parse)
        except TimeoutError:
            self.parses.release()
            raise BodyNotParsed("timeout", (), "тело запроса не получено вовремя") from None
        except BaseException:
            self.parses.release()
            raise
        loop = asyncio.get_running_loop()
        done.add_done_callback(lambda _: loop.call_soon_threadsafe(self.parses.release))
        return await asyncio.wrap_future(done)

    async def read_sync(self, request: Request) -> tuple[SyncRequest, int]:
        """The body of a sync request and the size of the sent changes (the projectBytes field of the log).

        Paths are checked by the valid_path rule; the section 3.6 limits are checked by the sync itself
        on the project after the changes.
        """
        limits = self.settings.limits
        max_body = limits.max_project_bytes * 6 + 1024 * 1024  # as in read_project: JSON is larger than the project
        try:
            req = await self.read_body(request, max_body, SyncRequest)
        except BodyNotParsed as e:
            # The field value does not go into the error text: it may be file content.
            where = ".".join(str(p) for p in e.loc) or "тело"
            raise ApiError(
                400,
                "BAD_REQUEST",
                f"Запрос не разобран: {where}: {e.kind}",
                reason="requestNotParsed",
                field=where if where not in ("", "тело") else "body",
            ) from None
        seen: set[str] = set()
        total = 0
        for change in req.changes:
            if not valid_path(change.path):
                raise ApiError(
                    400,
                    "BAD_REQUEST",
                    f"Недопустимый путь файла: {change.path[:80]!r}",
                    reason="pathInvalid",
                    path=change.path[:80],
                )
            if change.path in seen:
                raise ApiError(
                    400, "BAD_REQUEST", f"Файл {change.path} указан дважды", reason="pathTwice", path=change.path
                )
            seen.add(change.path)
            total += len(change.content.encode("utf-8")) if change.content is not None else 0
        return req, total

    def maintenance(self) -> list[dict[str, Any]]:
        """Daily tasks (accounts spec sections 2.5, 2.6, docs/tz-accounts.md): trash cleanup and database backup.

        Each task runs on its own: a failure of one does not stop the other and does not crash the service.
        Returns log lines. Time is the account database clock (tests replace it).
        """
        records: list[dict[str, Any]] = []
        day = datetime.fromtimestamp(self.accounts.clock() / 1000, UTC).strftime("%Y%m%d")
        tasks: list[tuple[str, Callable[[], dict[str, Any]]]] = []
        # Each cleanup has its own day mark: a failed one repeats at the next check, the other does not.
        cleanups: dict[str, Callable[[], dict[str, Any]]] = {
            "session-purge": lambda: {"purged": self.accounts.purge_sessions()},
            "trash-purge": lambda: {"purged": self.projects.purge_trash()},
        }
        tasks += [(op, task) for op, task in cleanups.items() if self._purged_day.get(op) != day]
        tasks.append(("backup", self._backup))
        for op, task in tasks:
            record: dict[str, Any] = {"time": datetime.now(UTC).isoformat(timespec="milliseconds"), "op": op}
            try:
                record.update(task())
                record["result"] = "ok"
                if op in cleanups:
                    self._purged_day[op] = day
            except Exception as e:  # noqa: BLE001
                record["result"] = "INTERNAL"
                record["error"] = f"{type(e).__name__}: {e}"[:500]
            if record.get("result") != "ok" or record.get("purged") or record.get("backup"):
                records.append(record)
        return records

    def _backup(self) -> dict[str, Any]:
        made = self.projects.backup(self.settings.data_dir / "backup")
        return {"backup": made.name} if made is not None else {}

    async def read_project[R: (BuildRequest, TestbenchRequest)](
        self, request: Request, model: type[R] = BuildRequest, guest: bool = False
    ) -> tuple[R, dict[str, str], int]:
        limits = self.settings.limits
        if guest:
            limits = dataclasses.replace(limits, max_project_bytes=self.settings.guest.max_project_bytes)
        # A JSON body is larger than the project: control and non-ASCII characters may be written through \u.
        max_body = limits.max_project_bytes * 6 + 1024 * 1024
        try:
            req = await self.read_body(request, max_body, self.project_models[model])
        except BodyNotParsed as e:
            if e.kind == "too_long" and e.loc == ("files",):
                raise ApiError(
                    413,
                    "PROJECT_TOO_LARGE",
                    f"В проекте больше {limits.max_files} файлов",
                    reason="tooManyFiles",
                    limit=limits.max_files,
                ) from None
            where = ".".join(str(p) for p in e.loc)
            raise ApiError(
                400,
                "BAD_REQUEST",
                f"Запрос не разобран: {where}: {e.msg}",
                reason="requestNotParsed",
                field=where if where not in ("", "тело") else "body",
            ) from None
        files: dict[str, str] = {}
        total = 0
        for f in req.files:
            if not valid_path(f.path):
                raise ApiError(
                    400,
                    "BAD_REQUEST",
                    f"Недопустимый путь файла: {f.path[:80]!r}",
                    reason="pathInvalid",
                    path=f.path[:80],
                )
            if f.path in files:
                raise ApiError(400, "BAD_REQUEST", f"Файл {f.path} указан дважды", reason="pathTwice", path=f.path)
            if f.path == CONFIG_FILE:
                raise ApiError(
                    400,
                    "BAD_REQUEST",
                    f"{CONFIG_FILE} передаётся полем config, а не файлом",
                    reason="configAsFile",
                    path=f.path,
                )
            size = len(f.content.encode("utf-8"))
            if size > limits.max_file_bytes:
                raise ApiError(
                    413,
                    "PROJECT_TOO_LARGE",
                    f"Файл {f.path} больше {limits.max_file_bytes // 1024} КБ",
                    reason="fileTooLarge",
                    path=f.path,
                    kilobytes=limits.max_file_bytes // 1024,
                )
            total += size
            files[f.path] = f.content
        for path in files:
            # The same path cannot be both a file and a folder.
            parts = path.split("/")
            for i in range(1, len(parts)):
                if "/".join(parts[:i]) in files:
                    raise ApiError(
                        400,
                        "BAD_REQUEST",
                        f"Путь {'/'.join(parts[:i])} назван и файлом, и папкой",
                        reason="pathFileAndFolder",
                        path="/".join(parts[:i]),
                    )
        if req.config is not None:
            # The settings are also a project file (fpgasim.json): the same limits apply to them.
            size = len(json.dumps(req.config, ensure_ascii=False).encode("utf-8"))
            if size > limits.max_file_bytes:
                raise ApiError(
                    413,
                    "PROJECT_TOO_LARGE",
                    f"{CONFIG_FILE} больше {limits.max_file_bytes // 1024} КБ",
                    reason="fileTooLarge",
                    path=CONFIG_FILE,
                    kilobytes=limits.max_file_bytes // 1024,
                )
            total += size
        if total > limits.max_project_bytes:
            raise ApiError(
                413,
                "PROJECT_TOO_LARGE",
                f"Проект больше {limits.max_project_bytes // (1024 * 1024)} МБ",
                reason="projectTooLarge",
                megabytes=limits.max_project_bytes // (1024 * 1024),
            )
        return req, files, total

    def guest_request(self, request: Request, body: bool = True) -> None:
        """What a guest's request must look like (decision 257). It is checked before the request is counted and
        before its body is read: a refused one costs the guest nothing.

        A page of another site can make its visitor's browser send a request without the Authorization header, and
        the visitor's address would pay for it. Three marks tell such a request:
        - a body (check, build) that is not application/json: the browser sends text/plain without asking the
          server, and for application/json it asks first and gets the site's name only (CORS);
        - an Origin that is neither the site's nor the server's own address; a program sends none;
        - a Sec-Fetch-Mode other than "cors": the site's page fetches, and a picture, a script, a link or a
          "no-cors" fetch of another page does not.
        """
        headers = request.headers
        if body and headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
            raise ApiError(400, "BAD_REQUEST", "Запрос гостя должен быть JSON: Content-Type: application/json")
        origin = headers.get("origin")
        own = origin is not None and urlsplit(origin).netloc == headers.get("host", "") != ""
        mode = headers.get("sec-fetch-mode")
        if (origin is not None and not own and origin not in self.settings.cors_origins) or mode not in (None, "cors"):
            raise ApiError(403, "FORBIDDEN", "Запросы гостя с этой страницы не принимаются")

    async def read_resolved(
        self, request: Request, owner: str = "", guest: bool = False
    ) -> tuple[BuildRequest, dict[str, str], int, Resolution]:
        """The project of a check or a build, read and resolved.

        Guests take turns for it (decision 257): requests_at_once at a time, requests_waiting more wait, the next
        one gets 503 BUSY; one guest has requests_per_guest in the turn and waiting, the next one gets 429.
        Reading and resolving cost the processor of the one service process and take no job, so the limits of jobs
        do not bound them. The turn ends before the cache is asked and a job is taken: a guest whose job runs does
        not hold a ready build of another. It is given back when the work ends, not when the request does: the
        thread of a dropped request still resolves.
        """

        async def work() -> tuple[BuildRequest, dict[str, str], int, Resolution]:
            req, files, size = await self.read_project(request, guest=guest)
            return req, files, size, await self.resolve(req, files)

        if not guest:
            return await work()
        guests = self.settings.guest
        if self.guest_turns_held.get(owner, 0) >= guests.requests_per_guest:
            raise TooMany
        if self.guest_turns.locked() and self.guest_turns_waiting >= guests.requests_waiting:
            raise Busy

        def leave() -> None:
            self.guest_turns_held[owner] -= 1
            if not self.guest_turns_held[owner]:
                del self.guest_turns_held[owner]

        self.guest_turns_held[owner] = self.guest_turns_held.get(owner, 0) + 1
        self.guest_turns_waiting += 1
        try:
            await self.guest_turns.acquire()
        except BaseException:
            leave()
            raise
        finally:
            self.guest_turns_waiting -= 1
        task = asyncio.ensure_future(work())

        def ended(task: asyncio.Future[Any]) -> None:
            self.guest_turns.release()
            leave()
            if not task.cancelled():
                task.exception()  # read here: the request that waited for it may be gone

        task.add_done_callback(ended)
        return await asyncio.shield(task)

    async def resolve(self, req: BuildRequest, files: dict[str, str]) -> Resolution:
        """The project is parsed in a separate thread: a large project does not stop other requests."""
        return await asyncio.to_thread(
            resolve,
            files,
            req.config,
            req.options.visibility,
            share_dir=self.settings.share_dir,
            toolchain=self.settings.toolchain,
            runtime=self.settings.runtime,
        )

    # --- Build ----------------------------------------------------------------------

    @staticmethod
    def _c_code(place: object, sources: dict[str, str]) -> Diagnostic:
        """The job found C code in what Verilator made of the design (decision 238). The place comes from the job, so
        only a file of the project and a line number are taken from it."""
        found = place if isinstance(place, dict) else {}
        file, line = found.get("file"), found.get("line")
        known = isinstance(file, str) and file in sources
        return diag(
            "project", "error", "C_CODE_UNSUPPORTED",
            "Вставки кода C в схему ($c, `systemc_*, DPI) не поддерживаются",
            file=file if known else None,
            line=line if known and type(line) is int and line > 0 else None,
        )  # fmt: skip

    def _meta(self, outcome: JobOutcome, sources: dict[str, str]) -> dict[str, Any]:
        """A job result as a cache entry: state, messages, ports."""
        result = outcome.result
        diagnostics = parse_verilator(result.get("verilatorLog", ""), self.gowin)
        failure: Diagnostic | None = None
        if outcome.status == "timeout":
            seconds = self.settings.limits.build_seconds
            failure = diag(
                "toolchain", "error", "BUILD_TIMEOUT", f"Сборка не уложилась в {seconds:g} с", seconds=seconds
            )
        elif outcome.status == "disk":
            failure = diag(
                "toolchain", "error", "BUILD_DISK_LIMIT", "Сборка заняла на диске больше допустимого",
                limit=self.settings.limits.job_disk_bytes,
            )  # fmt: skip
        elif outcome.status == "oom":
            failure = diag("toolchain", "error", "BUILD_OOM", "Сборке не хватило памяти")
        elif outcome.status == "too_large":
            failure = diag(
                "toolchain", "error", "WASM_TOO_LARGE", "Собранная схема больше допустимого размера",
                bytes=result.get("wasmBytes"), limit=self.settings.limits.max_wasm_bytes,
            )  # fmt: skip
        elif outcome.status == "c_code":
            failure = self._c_code(result.get("cCode"), sources)
        elif outcome.status == "toolchain_failed" or (outcome.status != "ok" and not has_errors(diagnostics)):
            failure = diag(
                "toolchain", "error", "TOOLCHAIN_FAILED", result.get("log", "") or "Сбой инструментов сборки"
            )
        if failure:
            diagnostics.append(failure)
        return {
            "status": "ok" if outcome.status == "ok" else "failed",
            "outcome": "toolchain_failed" if failure and failure["code"] == "TOOLCHAIN_FAILED" else outcome.status,
            "diagnostics": diagnostics,
            "ports": result.get("ports") if isinstance(result.get("ports"), list) else None,
            "timings": result.get("timings", {}),
            "wasmBytes": result.get("wasmBytes"),
        }

    async def _run_build(self, res: Resolution, owner: str) -> dict[str, Any]:
        assert res.job is not None and res.build_id is not None
        async with self.runner.job("build", res.job, res.sources, owner) as outcome:
            meta = self._meta(outcome, res.sources)
            # Failures that depend on the server load do not go to the cache: a repeated build may succeed.
            # A Verilator failure is cached only when it named an error in the project itself.
            if outcome.status in ("ok", "too_large", "c_code") or (
                outcome.status == "verilator_failed" and meta["outcome"] == "verilator_failed"
            ):
                artifacts = outcome.out_dir if outcome.status == "ok" else None
                try:
                    await asyncio.to_thread(self.cache.put, res.build_id, meta, artifacts)
                except OSError as e:
                    # The build files were not accepted (no file, a link instead of a file, size exceeded).
                    failure = diag("toolchain", "error", "TOOLCHAIN_FAILED", f"Файлы сборки не приняты: {e}")
                    return {**meta, "status": "failed", "outcome": "toolchain_failed",
                            "diagnostics": [*meta["diagnostics"], failure]}  # fmt: skip
            return meta

    async def build_meta(self, res: Resolution, owner: str) -> tuple[dict[str, Any], bool]:
        """A cache entry for the project and a hit flag. Identical builds do not run at the same time.

        A shared build takes the job slot behind whoever requested it first.
        """
        assert res.build_id is not None
        meta = await asyncio.to_thread(self.cache.get, res.build_id)
        if meta is not None:
            return meta, True
        if is_guest(owner):
            # Only a build that needs a job is refused: a ready build answers a guest whose day is used up
            # (decision 250), as a check does (decision 234).
            self.guest_day_check(owner)
        pending = self._inflight.get(res.build_id)
        if pending is not None:
            return await asyncio.shield(pending), False
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        future.add_done_callback(lambda f: f.cancelled() or f.exception())
        self._inflight[res.build_id] = future
        try:
            meta = await self._run_build(res, owner)
            future.set_result(meta)
            return meta, False
        except BaseException as e:
            if not future.done():
                # Those who wait for this build get the failure too; the limit of the first owner's own jobs is
                # not theirs, for them the server is busy.
                shared = isinstance(e, Exception) and not isinstance(e, TooMany)
                future.set_exception(e if shared else Busy())
            raise
        finally:
            del self._inflight[res.build_id]

    async def check_meta(self, res: Resolution, owner: str) -> dict[str, Any]:
        """Quick check: a ready build from the cache or Verilator without compilation."""
        assert res.job is not None and res.build_id is not None
        meta = await asyncio.to_thread(self.cache.get, res.build_id)
        if meta is not None and meta["outcome"] in ("ok", "verilator_failed", "c_code"):
            return meta
        if is_guest(owner):
            # Only a check that needs a job is refused: a ready build answers a guest whose day is used up.
            self.guest_day_check(owner, "check")
        async with self.runner.job("check", res.job, res.sources, owner) as outcome:
            if is_guest(owner):
                # Counted whatever the outcome: a check that ran out of its time took the job too (decision 234).
                self.guest_day_add(owner, "check")
            return self._meta(outcome, res.sources)

    # --- Testbench ------------------------------------------------------------------

    async def run_testbench(self, req: TestbenchRequest, files: dict[str, str], owner: str) -> dict[str, Any]:
        """The testbench operation (spec section 8.3): Icarus Verilog in the job, the output and the waveform file."""
        limits = self.settings.limits
        if req.testbench not in files or not req.testbench.lower().endswith(tuple(DESIGN_EXT)):
            raise ApiError(
                400,
                "BAD_REQUEST",
                f"Файла тестбенча {req.testbench[:80]!r} нет среди файлов Verilog проекта",
                reason="testbenchMissing",
                path=req.testbench[:80],
            )
        res = await asyncio.to_thread(
            resolve_testbench, files, req.config, req.testbench, share_dir=self.settings.share_dir
        )
        body: dict[str, Any] = {
            "status": "failed",
            "exitCode": None,
            "stdout": "",
            "truncated": False,
            "diagnostics": list(res.diagnostics),
            "vcd": None,
        }
        if res.failed or res.job is None:
            return body
        job = {
            **res.job,
            "tbSeconds": limits.tb_seconds,
            "maxOutputBytes": limits.tb_output_bytes,
            "maxVcdBytes": limits.tb_vcd_bytes,
        }
        diagnostics: list[Diagnostic] = body["diagnostics"]

        def fail(code: str, original: str, **args: Any) -> None:  # noqa: ANN401
            diagnostics.append(diag("toolchain", "error", code, original, **args))

        async with self.runner.job("testbench", job, res.sources, owner) as outcome:
            result = outcome.result
            diagnostics += parse_iverilog(str(result.get("compilerLog", "")))
            stdout = result.get("stdout")
            body["stdout"] = stdout if isinstance(stdout, str) else ""
            body["truncated"] = result.get("truncated") is True
            exit_code = result.get("exitCode")
            body["exitCode"] = exit_code if isinstance(exit_code, int) else None
            if outcome.status == "ok":
                body["status"] = "ok"
                if result.get("vcdTooLarge") is True:
                    megabytes = limits.tb_vcd_bytes // (1024 * 1024)
                    diagnostics.append(
                        diag(
                            "toolchain", "warning", "TB_VCD_TOO_LARGE",
                            f"Файл осциллограммы больше {megabytes} МБ: он не сохранён",
                            megabytes=megabytes,
                        )
                    )  # fmt: skip
                elif result.get("vcd") is True:
                    try:
                        run_id = await asyncio.to_thread(self.testbenches.put, outcome.out_dir / TB_DUMP)
                        body["vcd"] = f"/v1/artifacts/{run_id}/{TB_DUMP}"
                    except OSError as e:
                        fail("TOOLCHAIN_FAILED", f"Файл осциллограммы не принят: {e}")
            elif outcome.status == "timeout":
                body["status"] = "timeout"
                fail("TB_TIMEOUT", f"Тестбенч не уложился в {limits.tb_seconds:g} с", seconds=limits.tb_seconds)
            elif outcome.status == "compile_failed" and has_errors(diagnostics):
                pass  # the compiler named the errors
            elif outcome.status == "oom":
                fail("TB_OOM", "Тестбенчу не хватило памяти", megabytes=limits.tb_memory_mb)
            elif outcome.status == "disk":
                fail("TB_DISK_LIMIT", "Тестбенч занял на диске больше допустимого", limit=limits.job_disk_bytes)
            else:
                log = result.get("log") or result.get("compilerLog") or "Сбой инструментов тестбенча"
                fail("TOOLCHAIN_FAILED", "\n".join(str(log).splitlines()[-40:]))
        return body

    def response(self, res: Resolution, meta: dict[str, Any] | None) -> dict[str, Any]:
        diagnostics = list(res.diagnostics)
        ok = not res.failed
        if meta is not None:
            diagnostics += meta["diagnostics"]
            ok = ok and meta["status"] == "ok"
            if meta.get("ports") is not None:
                binding = bind(res, meta["ports"])
                diagnostics += binding
                ok = ok and not has_errors(binding)
        return {"status": "ok" if ok else "failed", "diagnostics": diagnostics, "resolved": res.resolved}


def create_app(settings: Settings | None = None, log: Callable[[dict[str, Any]], None] = default_log) -> FastAPI:
    settings = settings or load_settings()
    service = Service(settings, log)

    async def maintenance_loop() -> None:
        """Background tasks inside the service process, without cron: a check every hour, the work once a day."""
        while True:
            service.guest_today()  # a day that ended without a new guest request gets its summary too
            try:
                for record in await asyncio.to_thread(service.maintenance):
                    service.log(record)
            except Exception as e:  # noqa: BLE001 — a failure of a background task does not crash the service
                service.log({"op": "maintenance", "result": "INTERNAL", "error": f"{type(e).__name__}: {e}"[:500]})
            await asyncio.sleep(MAINTENANCE_SECONDS)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(maintenance_loop())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            service.guest_summary()

    app = FastAPI(title="FPGA SIM build server", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.service = service
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=86400,
    )

    @app.exception_handler(ApiError)
    async def api_error(request: Request, e: ApiError) -> JSONResponse:
        return error_response(e.status, e.code, e.text, e.values)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, e: StarletteHTTPException) -> JSONResponse:
        return error_response(e.status_code, HTTP_CODES.get(e.status_code, "ERROR"), str(e.detail))

    Handler = Callable[[dict[str, Any], Principal | None], Awaitable[dict[str, Any] | Response]]

    def new_record(op: str) -> dict[str, Any]:
        return {
            "time": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "owner": None,
            "auth": None,
            "op": op,
            "buildId": None,
            "cached": None,
            "result": None,
            "projectBytes": None,
        }

    async def logged(
        request: Request, op: str, handler: Handler, auth: bool = True, plain: bool = False, guest: bool = False
    ) -> Response:
        """One log line per request (spec section 8.7, accounts spec section 3.7, docs/tz-accounts.md).

        Sources, passwords and session tokens are not written to the log. auth=False is an operation without the
        Authorization header (login). A handler may return a ready response. plain=True answers errors with a
        text/plain body in English (/v1/llm, decision 216). guest=True admits a request without the header as a
        guest when [guest] is on (decision 220).
        """

        def failure(status: int, code: str, text: str, values: dict[str, str | int] | None = None) -> Response:
            if plain:
                return PlainTextResponse(LLM_TEXTS.get(code, text), status_code=status)
            return error_response(status, code, text, values)

        started = time.monotonic()
        record = new_record(op)
        try:
            principal = None
            if auth:
                principal = service.principal(request, record, guest)
                record["owner"], record["auth"] = principal.owner, principal.auth
            body = await handler(record, principal)
            if isinstance(body, Response):
                record["result"] = "ok"
                response = body
            else:
                body["durationMs"] = round((time.monotonic() - started) * 1000)
                record["result"] = body.get("status", "ok")
                response = JSONResponse(body)
        except AccountsError as e:
            record["result"] = e.code
            response = failure(e.status, e.code, e.text, e.values)
        except ApiError as e:
            record["result"] = e.code
            response = failure(e.status, e.code, e.text, e.values)
        except Busy:
            record["result"] = "BUSY"
            response = failure(503, "BUSY", "Сервер занят, повторите позже")
        except TooMany:
            record["result"] = "RATE_LIMITED"
            response = failure(429, "RATE_LIMITED", "Слишком много ваших заданий сразу, дождитесь ответа на предыдущие")
        except ClientDisconnect:
            record["result"] = "DISCONNECTED"
            response = failure(400, "BAD_REQUEST", "Запрос оборван", {"reason": "requestCut"})
        except Exception as e:  # noqa: BLE001
            # An unexpected failure: a response in the general shape of section 8.3,
            # the cause goes to the log, not to the client.
            record["result"] = "INTERNAL"
            record["error"] = f"{type(e).__name__}: {e}"[:500]
            response = failure(500, "INTERNAL", "Внутренняя ошибка сервера")
        if service.keys.error:
            record["keysError"] = service.keys.error
        record["durationMs"] = round((time.monotonic() - started) * 1000)
        service.log(record)
        if record["auth"] == "guest" and op in ("build", "check"):
            service.guest_note(record)
        return response

    @app.get("/v1/health")
    async def health() -> dict[str, Any]:
        # guest: builds without an account are on (decision 220); the page offers them without a credential.
        return {"status": "ok", "guest": settings.guest.enabled}

    @app.get("/v1/info")
    async def info(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            assert principal is not None
            user = service.accounts.user(principal.owner) if principal.auth == "session" else None
            model = None if principal.limit_id in settings.assistant.refused else service.model
            return {
                **settings.versions,
                "limits": dataclasses.asdict(settings.limits),
                "owner": principal.owner,
                "auth": principal.auth,
                "user": user,
                # A principal refused the assistant sees it as off (decision 248).
                "assistant": {
                    "enabled": model is not None,
                    "model": model.name if model is not None else None,
                },
                "llm": {
                    "enabled": service.lab_model is not None,
                    "allowed": principal.limit_id in settings.llm.principals,
                },
            }

        return await logged(request, "info", handler)

    # --- Login and session (accounts spec section 3.1, docs/tz-accounts.md) -----------

    def session_of(principal: Principal | None) -> Principal:
        """Operations on the own account: a key is not allowed to use them."""
        assert principal is not None
        if principal.auth != "session":
            raise ApiError(
                403, "FORBIDDEN", "Операция доступна только после входа по логину и паролю", reason="passwordSignIn"
            )
        service.rate_limit(principal.limit_id, "account")
        return principal

    def client_address(request: Request) -> str:
        """The address for the sign-in counters and the password queue (decision 231): by the group a guest is named
        by, and an IPv4 address written as IPv6 (::ffff:a.b.c.d) counts as that IPv4 address, not as the network ::/64
        that all such addresses share."""
        address = request_address(request)
        try:
            ip = ipaddress.ip_address(address.strip())
        except ValueError:
            return address_group(address)
        mapped = ip.ipv4_mapped if ip.version == 6 else None
        return str(mapped) if mapped else address_group(address)

    @app.post("/v1/auth/login")
    async def login(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], _: Principal | None) -> dict[str, Any]:
            req = await service.read_small(request, LoginRequest)
            name = req.login.strip().lower()
            address = client_address(request)
            guard = service.login_guard
            # A login that breaks the account rule does not exist: it goes into the failure counter as one string,
            # so that long random logins do not take memory.
            known = name if LOGIN_RE.fullmatch(name) else ""
            # A password typed into the login field must not reach the log: only the login of an account is written,
            # for the others the address of the visitor (decision 241).
            if known and service.accounts.user(known) is not None:
                record["login"] = known
            else:
                record["login"], record["address"] = None, address
            async with service.password_turn(known, address):
                if guard.locked(known, address):
                    raise ApiError(429, "LOGIN_LOCKED", LOGIN_LOCKED)
                found = service.accounts.password_hash(known) if known else None
                ok = await asyncio.to_thread(verify_login, req.password, found[0] if found else None)
                # The account is checked again when the session opens: while the hash was computed, it could have been
                # deleted, disabled or given a new password.
                token = service.accounts.open_session(known, found[0]) if ok and found and found[1] else None
                if token is None:
                    guard.fail(known, address)
                    if guard.locked(known, address):
                        raise ApiError(429, "LOGIN_LOCKED", LOGIN_LOCKED)
                    raise ApiError(401, "BAD_CREDENTIALS", BAD_CREDENTIALS)
                guard.succeed(known, address)
            record["owner"], record["auth"] = name, "session"
            return {"token": token, "user": service.accounts.user(name)}

        return await logged(request, "login", handler, auth=False)

    @app.post("/v1/auth/logout")
    async def logout(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            me = session_of(principal)
            assert me.session is not None
            service.accounts.close_session(me.session)
            return {"status": "ok"}

        return await logged(request, "logout", handler)

    @app.post("/v1/auth/password")
    async def change_password(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            me = session_of(principal)
            req = await service.read_small(request, PasswordRequest)
            check_password(req.new)
            address = client_address(request)
            async with service.password_turn(me.owner, address):
                if service.login_guard.locked(me.owner, address):
                    raise ApiError(429, "LOGIN_LOCKED", LOGIN_LOCKED)
                found = service.accounts.password_hash(me.owner)
                ok = await asyncio.to_thread(verify_login, req.current, found[0] if found else None)
                if not ok:
                    service.login_guard.fail(me.owner, address)
                    raise ApiError(401, "BAD_CREDENTIALS", "Неверный текущий пароль")
                service.accounts.set_password(me.owner, await asyncio.to_thread(hash_password, req.new), me.session)
            return {"status": "ok"}

        return await logged(request, "password", handler)

    # --- Users (accounts spec section 3.4, docs/tz-accounts.md) -----------------------

    def admin_of(principal: Principal | None, record: dict[str, Any], target: str | None = None) -> Principal:
        assert principal is not None
        service.rate_limit(principal.limit_id, "account")
        service.admin(principal)
        if target is not None:
            record["target"] = target[:64]
            check_login(target)
        return principal

    @app.get("/v1/admin/users")
    async def list_users(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            admin_of(principal, record)
            return {"users": service.accounts.users()}

        return await logged(request, "admin-users", handler)

    @app.post("/v1/admin/users")
    async def add_user(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            admin_of(principal, record)
            req = await service.read_small(request, NewUserRequest)
            record["target"] = req.login[:64]
            check_login(req.login)
            password = new_password()
            user = service.accounts.add_user(
                req.login, req.name, req.role, await asyncio.to_thread(hash_password, password)
            )
            return {"user": user, "password": password}

        return await logged(request, "admin-user-add", handler)

    @app.patch("/v1/admin/users/{target}")
    async def update_user(request: Request, target: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            me = admin_of(principal, record, target)
            req = await service.read_small(request, UserChangeRequest)
            changes = req.model_dump(exclude_none=True)
            return {"user": service.accounts.update_user(me.owner, target, changes)}

        return await logged(request, "admin-user-update", handler)

    @app.post("/v1/admin/users/{target}/password")
    async def reset_password(request: Request, target: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            me = admin_of(principal, record, target)
            password = new_password()
            # A session that changed the password stays (section 2.3): it exists only when the account is its own.
            service.accounts.set_password(target, await asyncio.to_thread(hash_password, password), me.session)
            return {"password": password}

        return await logged(request, "admin-user-password", handler)

    @app.delete("/v1/admin/users/{target}")
    async def delete_user(request: Request, target: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            me = admin_of(principal, record, target)
            service.accounts.delete_user(me.owner, target)
            return {"status": "ok"}

        return await logged(request, "admin-user-delete", handler)

    # --- Projects (accounts spec sections 3.2, 3.3, docs/tz-accounts.md) --------------

    def own_project(record: dict[str, Any], project_id: str) -> str:
        record["project"] = project_id[:64]
        return project_id

    @app.get("/v1/projects")
    async def list_projects(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            me = session_of(principal)
            return service.projects.of_user(me.owner)

        return await logged(request, "projects", handler)

    @app.post("/v1/projects/{project_id}/sync")
    async def sync_project(request: Request, project_id: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            assert principal is not None
            if principal.auth != "session":
                raise ApiError(
                    403, "FORBIDDEN", "Операция доступна только после входа по логину и паролю", reason="passwordSignIn"
                )
            service.rate_limit(principal.limit_id, "sync")
            own_project(record, project_id)
            req, record["projectBytes"] = await service.read_sync(request)
            changes = [Change(c.path, c.content, c.baseRev) for c in req.changes]
            meta = (req.meta.name, req.meta.board) if req.meta is not None else None
            # A SQLite transaction waits for the write lock: outside the event loop.
            if req.generation is None and (req.since or any(c.base_rev for c in changes)):
                # Revisions apply only within their database generation:
                # without it there is nothing to compare them with.
                raise ApiError(
                    400, "BAD_REQUEST", "Запрос с ревизиями обязан нести поле generation", reason="generationMissing"
                )
            body = await asyncio.to_thread(
                service.projects.sync, principal.owner, project_id, req.since, meta, changes, req.generation
            )
            if not body.get("stale") and not body["deleted"]:
                record["applied"], record["conflicts"] = len(body["applied"]), len(body["conflicts"])
            return body

        return await logged(request, "sync", handler)

    @app.delete("/v1/projects/{project_id}")
    async def delete_project(request: Request, project_id: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            me = session_of(principal)
            service.projects.delete(me.owner, own_project(record, project_id))
            return {"status": "ok"}

        return await logged(request, "project-delete", handler)

    # --- User projects (accounts spec section 3.5, docs/tz-accounts.md) ----------------

    @app.get("/v1/admin/users/{target}/projects")
    async def user_projects(request: Request, target: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            admin_of(principal, record, target)
            if service.accounts.user(target) is None:
                raise ApiError(404, "NOT_FOUND", f"Пользователя {target} нет", reason="userMissing", login=target)
            return service.projects.of_user(target, admin=True)

        return await logged(request, "admin-projects", handler)

    @app.get("/v1/admin/projects/{project_id}")
    async def admin_project(request: Request, project_id: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            admin_of(principal, record)
            return service.projects.read(own_project(record, project_id))

        return await logged(request, "admin-project", handler)

    @app.post("/v1/admin/projects/{project_id}/restore")
    async def restore_project(request: Request, project_id: str) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            admin_of(principal, record)
            service.projects.restore(own_project(record, project_id))
            return {"status": "ok"}

        return await logged(request, "admin-project-restore", handler)

    # --- Build ----------------------------------------------------------------------

    def note_build(principal: Principal, record: dict[str, Any]) -> None:
        """A build or testbench request from a session updates last_build of the account (section 3.7).

        A database failure does not stop the build: the cause goes to the log.
        """
        if principal.auth != "session":
            return
        try:
            service.accounts.note_build(principal.owner)
        except Exception as e:  # noqa: BLE001
            record["accountsError"] = f"{type(e).__name__}: {e}"[:500]

    @app.post("/v1/check")
    async def check(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            assert principal is not None
            guest = principal.auth == "guest"
            if guest:
                service.guest_request(request)
            service.rate_limit(principal.limit_id, "check")
            req, files, record["projectBytes"], res = await service.read_resolved(request, principal.limit_id, guest)
            record["buildId"] = res.build_id
            meta = None if res.failed else await service.check_meta(res, principal.limit_id)
            return service.response(res, meta)

        return await logged(request, "check", handler, guest=True)

    @app.post("/v1/assistant")
    async def assistant(request: Request) -> JSONResponse:
        """One model call of the assistant (decision 175); the browser runs the tool loop."""

        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            assert principal is not None
            owner = principal.limit_id
            # Before the body is read and anything is counted or sent to the check (decision 248).
            if owner in settings.assistant.refused:
                raise ApiError(403, "FORBIDDEN", "Этому ключу или аккаунту помощник недоступен")
            service.rate_limit(owner, "assistant")
            messages, language = await service.read_assistant(request)
            model = service.model
            if model is None:
                raise ApiError(503, "ASSISTANT_OFF", "Помощник на сервере выключен")
            size = len(json.dumps(messages, ensure_ascii=False).encode())
            estimate = Usage(size // BYTES_PER_TOKEN, MAX_TOKENS, 0, 0)
            failed = ("ASSISTANT_FAILED", "Помощник не ответил: учёт не записан")
            # First the counts of a call whose write failed: its estimate may be far over what it cost.
            service.settle_late(service.usage, *failed)
            service.assistant_allowed(owner, estimate.total)
            if owner in service.assistant_owners:
                raise ApiError(
                    429, "RATE_LIMITED", "Дождитесь ответа помощника на предыдущий вопрос", reason="assistantPending"
                )
            if len(service.assistant_owners) >= settings.limits.assistant_calls_at_once:
                raise ApiError(
                    503, "BUSY", "Помощник занят другими вопросами, повторите через минуту", reason="assistantBusy"
                )
            question = last_text(messages)
            if question is not None and len(question) > MAX_QUESTION:
                raise ApiError(413, "ASSISTANT_TOO_LONG", "Вопрос слишком длинный", reason="assistantQuestionTooLong")
            guard = service.guard
            assert guard is not None  # no check means no model (decision 188)
            on_failure = service.guard_on_failure

            def checked_call() -> Verdict | Reply:
                # Only a new question is checked; the turns of tool results continue a question that passed.
                if question is not None:
                    try:
                        verdict = guard.check(question, *context(messages))
                    except GuardFailed as e:
                        record["guard"] = f"failed: {e}"
                        if on_failure == "block":
                            raise
                    else:
                        record["guard"] = verdict.reason or "pass"
                        record["guardScores"] = verdict.scores
                        if verdict.reason:
                            return verdict
                return model.call(messages, language)

            # The limits are read again and the estimate is written with no await in between: the calls of other
            # owners that started while this request was read are counted (decision 232).
            service.settle_late(service.usage, *failed)
            service.assistant_allowed(owner, estimate.total)
            reservation = service.reserve(service.usage, owner, model.name, estimate, *failed)
            # What the call cost: nothing until the model is known to have been reached; None is "the estimate".
            cost: Iterable[tuple[str, Usage]] | None = None
            try:
                service.assistant_owners.add(owner)
                loop = asyncio.get_running_loop()
                result = await loop.run_in_executor(service.assistant_pool, checked_call)
                cost = () if isinstance(result, Verdict) else result.spent or ((result.model, result.usage),)
            except GuardFailed as e:
                cost = ()
                raise ApiError(
                    502, "ASSISTANT_FAILED", f"Проверка вопроса не ответила: {e}", reason="assistantCheckFailed"
                ) from None
            except ModelFailed as e:
                cost = None if e.maybe_paid else ()
                raise ApiError(502, "ASSISTANT_FAILED", f"Помощник не ответил: {e}") from None
            finally:
                # Any other way out (the request was dropped while the model worked) counts the estimate.
                service.assistant_owners.discard(owner)
                service.settle(service.usage, reservation, owner, cost, record)
            if isinstance(result, Verdict):
                text = "Вопрос не о проекте и не о ПЛИС" if result.reason == "assistantOffTopic" else "Вопрос отклонён"
                raise ApiError(422, "ASSISTANT_DECLINED", text, reason=result.reason)
            reply = result
            usage: Usage = reply.usage
            record.update(
                model=reply.model,
                tokensIn=usage.input,
                tokensOut=usage.output,
                cacheRead=usage.cache_read,
                cacheWrite=usage.cache_write,
                stopReason=reply.stop_reason,
            )
            return {
                "content": reply.content,
                "stop_reason": reply.stop_reason,
                "usage": {
                    "input": usage.input,
                    "output": usage.output,
                    "cacheRead": usage.cache_read,
                    "cacheWrite": usage.cache_write,
                },
            }

        return await logged(request, "assistant", handler)

    # --- The agent lab's model relay (decisions 211, 216) -------------------------------

    def lab_principal(principal: Principal | None) -> Principal:
        """Only the principals of [llm] principals; the others use their own provider key in the lab."""
        assert principal is not None
        if principal.limit_id not in settings.llm.principals:
            raise ApiError(
                403,
                "FORBIDDEN",
                "This key or account cannot use the lab's model. Add your own AI provider key in the AI model "
                "settings.",
            )
        return principal

    @app.get("/v1/llm/models")
    async def llm_models(request: Request) -> Response:
        """The models of the relay in the OpenAI list format; 403 tells the page the principal is not allowed."""

        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any] | Response:
            lab_principal(principal)
            if service.lab_model is None:
                raise ApiError(503, "LLM_OFF", "The lab's model is off on this server.")
            data = [{"id": m, "object": "model", "owned_by": "anthropic"} for m in settings.llm.models]
            return JSONResponse({"object": "list", "data": data})

        return await logged(request, "llm-models", handler, plain=True)

    @app.post("/v1/llm/chat/completions")
    async def llm_chat(request: Request) -> Response:
        """One model call of the agent lab: OpenAI format in, an OpenAI event stream out (decision 216)."""

        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any] | Response:
            owner = lab_principal(principal).limit_id
            service.rate_limit(owner, "llm")
            model = service.lab_model
            if model is None:
                raise ApiError(503, "LLM_OFF", "The lab's model is off on this server.")
            body = bytearray()
            async for chunk in request.stream():
                body += chunk
                if len(body) > MAX_LLM_BODY:
                    raise ApiError(413, "LLM_TOO_LONG", "The conversation is too long; start a new one.")
            try:
                lab_request = to_anthropic(json.loads(bytes(body)))
            except ValueError as e:
                raise ApiError(400, "BAD_REQUEST", str(e)) from None
            if lab_request.model not in settings.llm.models:
                allowed = ", ".join(settings.llm.models)
                raise ApiError(400, "BAD_REQUEST", f"The lab's model serves only: {allowed}.")
            llm = settings.llm
            # A day limit counts the request at its estimate: what is spent and the estimate together must fit
            # (decision 249). The estimate is written before the call, with no await since the limits were read
            # (decision 232).
            estimate = Usage(len(body) // BYTES_PER_TOKEN, llm.max_tokens, 0, 0)
            reserved = spend([(lab_request.model, estimate)])
            failed = ("LLM_FAILED", "The lab's model did not answer: the spend record could not be written.")
            service.settle_late(service.lab_usage, *failed)
            if service.lab_usage.dollars_today(owner) + reserved > llm.dollars_per_day:
                raise ApiError(429, "LLM_LIMIT", "The daily limit of the lab's model is spent; it renews at 00:00 UTC.")
            if service.lab_usage.dollars_today() + reserved > llm.dollars_per_day_total:
                raise ApiError(429, "LLM_LIMIT", "The lab's model is out of its daily budget; it renews at 00:00 UTC.")
            limits = settings.limits
            if service.lab_calls.get(owner, 0) >= limits.llm_calls_per_owner:
                raise ApiError(429, "RATE_LIMITED", "Too many model calls in flight; wait for the running ones.")
            # A key may be given to many people (the judges' link): one address must not spend it for the others.
            # An account is one person and has no share by address.
            visitors = service.lab_visitors
            visitor = guest_owner(client_address(request)) if principal and principal.auth == "key" else None
            if visitor is not None:
                if visitors.dollars(visitor) + reserved > llm.dollars_per_day_per_address:
                    raise ApiError(
                        429, "LLM_LIMIT", "Your share of the lab's model for today is spent; it renews at 00:00 UTC."
                    )
                if visitors.calls.get(visitor, 0) >= limits.llm_calls_per_address:
                    raise ApiError(429, "RATE_LIMITED", "Too many model calls in flight; wait for the running ones.")
            if sum(service.lab_calls.values()) >= limits.llm_calls_at_once:
                raise ApiError(503, "BUSY", "The lab's model is busy; try again in a minute.")
            reservation = service.reserve(service.lab_usage, owner, lab_request.model, estimate, *failed)
            cost: Iterable[tuple[str, Usage]] | None = None  # None is "the estimate": any way out not named below
            service.lab_calls[owner] = service.lab_calls.get(owner, 0) + 1
            if visitor is not None:
                visitors.start(visitor, reserved)
            try:
                loop = asyncio.get_running_loop()
                reply = await loop.run_in_executor(service.lab_pool, model.call, lab_request)
                cost = reply.spent or ((reply.model, reply.usage),)
            except ModelFailed as e:
                cost = None if e.maybe_paid else ()
                raise ApiError(502, "LLM_FAILED", f"The lab's model did not answer: {e}") from None
            finally:
                service.lab_calls[owner] -= 1
                if not service.lab_calls[owner]:
                    del service.lab_calls[owner]
                if cost is not None:
                    cost = tuple(cost)
                if visitor is not None:
                    visitors.end(visitor, 0.0 if cost is None else spend(cost) - reserved)
                service.settle(service.lab_usage, reservation, owner, cost, record)
            usage: Usage = reply.usage
            record.update(
                model=reply.model,
                tokensIn=usage.input,
                tokensOut=usage.output,
                cacheRead=usage.cache_read,
                cacheWrite=usage.cache_write,
                stopReason=reply.stop_reason,
            )
            return Response(
                to_openai_stream(reply), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
            )

        return await logged(request, "llm", handler, plain=True)

    @app.post("/v1/build")
    async def build(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            assert principal is not None
            guest = principal.auth == "guest"
            if guest:
                service.guest_request(request)
            service.rate_limit(principal.limit_id, "build")
            note_build(principal, record)
            req, files, record["projectBytes"], res = await service.read_resolved(request, principal.limit_id, guest)
            record["buildId"] = res.build_id
            meta: dict[str, Any] | None = None
            cached = False
            if not res.failed:
                meta, cached = await service.build_meta(res, principal.limit_id)
                if guest and not cached:
                    service.guest_day_add(principal.limit_id)
            record["cached"] = cached
            body = service.response(res, meta)
            body = {"status": body["status"], "buildId": res.build_id, "cached": cached, **body}
            if body["status"] == "ok":
                base = f"/v1/artifacts/{res.build_id}"
                body["artifacts"] = {"wasm": f"{base}/sim.wasm", "js": f"{base}/sim.mjs"}
            return body

        return await logged(request, "build", handler, guest=True)

    @app.post("/v1/testbench")
    async def testbench(request: Request) -> JSONResponse:
        async def handler(record: dict[str, Any], principal: Principal | None) -> dict[str, Any]:
            assert principal is not None
            service.rate_limit(principal.limit_id, "testbench")
            note_build(principal, record)
            req, files, record["projectBytes"] = await service.read_project(request, TestbenchRequest)
            return await service.run_testbench(req, files, principal.limit_id)

        return await logged(request, "testbench", handler)

    @app.get("/v1/artifacts/{build_id}/{name}")
    async def artifact(request: Request, build_id: str, name: str) -> Response:
        started = time.monotonic()
        record = new_record("artifacts")
        record["buildId"] = build_id[:64]
        response: Response
        try:
            principal = service.principal(request, record, guest=True)
            record["owner"], record["auth"] = principal.owner, principal.auth
            if principal.auth == "guest":
                service.guest_request(request, body=False)
            # A file is up to 16 MB and is asked for twice a build: a loop on one is stopped here (decision 257).
            service.rate_limit(principal.limit_id, "artifacts")
            if build_id.startswith("tb-") and principal.auth == "guest":
                # A guest runs no testbench; build files are named by the input hash, which a guest knows only
                # from its own build (decision 220).
                raise ApiError(401, "UNAUTHORIZED", "Нужен действующий сеанс или ключ")
            if build_id.startswith("tb-"):
                # The testbench waveform file is kept for an hour (spec section 8.3).
                path = await asyncio.to_thread(service.testbenches.get, build_id, name)
                media_type, cache_control = "text/plain; charset=utf-8", "private, max-age=3600"
            else:
                path = await asyncio.to_thread(service.cache.artifact, build_id, name)
                # "private": the files need a credential, so a shared cache (a CDN) must not keep them (decision 233).
                media_type, cache_control = ARTIFACTS.get(name, ""), "private, max-age=31536000, immutable"
            if path is None:
                raise ApiError(404, "NOT_FOUND", "Такого файла сборки нет", reason="buildFileMissing")
            record["result"] = "ok"
            response = FileResponse(path, media_type=media_type, headers={"Cache-Control": cache_control})
        except ApiError as e:
            record["result"] = e.code
            response = error_response(e.status, e.code, e.text, e.values)
        record["durationMs"] = round((time.monotonic() - started) * 1000)
        service.log(record)
        return response

    return app
