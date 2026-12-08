"""Shared fixtures for the backend tests.

Tests are `async def` (pytest-asyncio, auto mode) and talk to `app.main:app` in-process
through httpx, so `time-machine` moves the app's clock too. Before every test:

- every table in the public schema except `alembic_version` is emptied;
- the first admin is created with the app's own command
  `python -m app.cli create-admin admin@example.com`;
- Mailpit is emptied and the fake AI server is reset;
- the app's lifespan is started afresh (and stopped after the test), so the login-link
  rate-limit counters, which the app keeps in `limits` in-memory storage created in its
  lifespan, start empty in every test.

Fixtures: client, request_link, allow, user_client, outbox, clock, use_scenario, llm_calls;
for projects and the chat: new_project, upload_photo, send_message, start_message, pdf_text.
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable
from urllib.parse import parse_qs, unquote, urlparse

import asyncpg
import httpx
import pytest
import time_machine
from asgi_lifespan import LifespanManager
from httpx_sse import ServerSentEvent, aconnect_sse
from pypdf import PdfReader

MAILPIT_URL = os.environ.get("MAILPIT_URL", "http://mailpit:8025").rstrip("/")
LLM_MOCK_URL = os.environ.get("LLM_MOCK_URL", "http://llm-mock:9000").rstrip("/")
ADMIN_EMAIL = "admin@example.com"
# Cloudflare's dummy token; the test secret key (TURNSTILE_SECRET_KEY in the test stack) accepts it.
CAPTCHA_TEST_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"
BASE_URL = "http://testserver"
SERVICE_WAIT_SECONDS = 60
MAIL_SETTLE_SECONDS = 0.3
MAIL_MAX_WAIT_SECONDS = 10
FILES_DIR = Path(__file__).parent / "fixtures" / "files"
FIRST_EVENT_TIMEOUT_SECONDS = 30


# --------------------------------------------------------------------------- helpers


def _pg_dsn() -> str:
    url = os.environ["DATABASE_URL"]
    return re.sub(r"^postgres(?:ql)?\+\w+://", "postgresql://", url)


async def _run_cli(*args: str) -> None:
    """Run the app's own command line (`python -m app.cli ...`) like an operator would."""
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "app.cli", *args,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise AssertionError(
            f"`python -m app.cli {' '.join(args)}` failed with exit code {proc.returncode}\n"
            f"stdout:\n{out.decode(errors='replace')}\nstderr:\n{err.decode(errors='replace')}"
        )


async def _empty_tables() -> None:
    conn = await asyncpg.connect(_pg_dsn())
    try:
        await conn.execute("SET lock_timeout = '10s'")
        rows = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
        )
        if rows:
            names = ", ".join('public."{}"'.format(r["tablename"].replace('"', '""')) for r in rows)
            await conn.execute(f"TRUNCATE TABLE {names} RESTART IDENTITY CASCADE")
    finally:
        await conn.close()


async def _wait_for(url: str, what: str) -> None:
    deadline = time.monotonic() + SERVICE_WAIT_SECONDS
    last_error: Exception | None = None
    async with httpx.AsyncClient(timeout=3) as http:
        while time.monotonic() < deadline:
            try:
                r = await http.get(url)
                if r.status_code < 500:
                    return
            except httpx.HTTPError as exc:
                last_error = exc
            await asyncio.sleep(0.5)
    raise AssertionError(f"{what} at {url} did not answer within {SERVICE_WAIT_SECONDS}s: {last_error!r}")


def token_from_link(link: str) -> str:
    """The `token` query parameter of a login link."""
    return parse_qs(urlparse(link).query)["token"][0]


_URL_IN_TEXT = re.compile(r"https?://[^\s<>\"'\]]+")
_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def _links(text: str, html_body: str) -> list[str]:
    found: list[str] = []
    for url in _URL_IN_TEXT.findall(text or ""):
        found.append(url.rstrip(".,;:!?)"))
    for href in _HREF.findall(html_body or ""):
        href = html.unescape(href).strip()
        if href.startswith(("http://", "https://")):
            found.append(href)
    unique: list[str] = []
    for url in found:
        if url not in unique:
            unique.append(url)
    return unique


def _created(summary: dict[str, Any]) -> datetime:
    raw = summary.get("Created") or "1970-01-01T00:00:00Z"
    raw = re.sub(r"(\.\d{6})\d+", r"\1", raw).replace("Z", "+00:00")
    return datetime.fromisoformat(raw)


async def _mailpit_summaries(http: httpx.AsyncClient) -> list[dict[str, Any]]:
    r = await http.get(f"{MAILPIT_URL}/api/v1/messages", params={"start": 0, "limit": 10000})
    r.raise_for_status()
    return r.json().get("messages") or []


async def _settled_summaries(http: httpx.AsyncClient) -> list[dict[str, Any]]:
    """All messages, once Mailpit has stopped receiving new ones for a moment."""
    deadline = time.monotonic() + MAIL_MAX_WAIT_SECONDS
    previous = await _mailpit_summaries(http)
    while True:
        await asyncio.sleep(MAIL_SETTLE_SECONDS)
        current = await _mailpit_summaries(http)
        if len(current) == len(previous) or time.monotonic() > deadline:
            return current
        previous = current


# --------------------------------------------------------------------------- per-test reset


@pytest.fixture(scope="session")
async def _services_up() -> None:
    await _wait_for(f"{MAILPIT_URL}/api/v1/messages?limit=1", "Mailpit")
    await _wait_for(f"{LLM_MOCK_URL}/_mock/health", "llm-mock")


@pytest.fixture(autouse=True)
async def _fresh_state(_services_up: None) -> None:
    await _empty_tables()
    await _run_cli("create-admin", ADMIN_EMAIL)
    async with httpx.AsyncClient(timeout=10) as http:
        (await http.delete(f"{MAILPIT_URL}/api/v1/messages")).raise_for_status()
        (await http.post(f"{LLM_MOCK_URL}/_mock/reset")).raise_for_status()


@pytest.fixture
async def _app(_fresh_state: None):
    from app.main import app  # the app under test, loaded as-is

    async with LifespanManager(app, startup_timeout=60, shutdown_timeout=60) as manager:
        yield manager.app


def _new_client(asgi_app: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=asgi_app), base_url=BASE_URL, timeout=60)


# --------------------------------------------------------------------------- fixtures


@pytest.fixture
async def client(_app: Any):
    """httpx.AsyncClient talking to app.main:app, not logged in, keeps cookies."""
    async with _new_client(_app) as c:
        yield c


@pytest.fixture
def request_link() -> Callable[..., Awaitable[httpx.Response]]:
    """`await request_link(client, email, locale="hr", captcha=True)` -> the response."""

    async def _request_link(c: httpx.AsyncClient, email: str, locale: str = "hr", captcha: bool = True) -> httpx.Response:
        body: dict[str, Any] = {"email": email, "locale": locale}
        if captcha:
            body["captcha_token"] = CAPTCHA_TEST_TOKEN
        return await c.post("/api/auth/magic-link", json=body)

    return _request_link


@pytest.fixture
def outbox() -> Callable[..., Awaitable[list[dict[str, Any]]]]:
    """`await outbox(to=None)` -> emails from Mailpit, oldest first:
    {"to", "subject", "text", "language", "links", "sent_at"}."""

    async def _outbox(to: str | None = None) -> list[dict[str, Any]]:
        wanted = to.strip().lower() if to is not None else None
        async with httpx.AsyncClient(timeout=10) as http:
            summaries = await _settled_summaries(http)
            if wanted is not None:
                summaries = [
                    m for m in summaries
                    if any((a.get("Address") or "").strip().lower() == wanted for a in (m.get("To") or []))
                ]
            # Mailpit lists newest first; sort oldest first by arrival time.
            order = {m["ID"]: i for i, m in enumerate(summaries)}
            summaries.sort(key=lambda m: (_created(m), -order[m["ID"]]))
            mails: list[dict[str, Any]] = []
            for m in summaries:
                detail = await http.get(f"{MAILPIT_URL}/api/v1/message/{m['ID']}")
                detail.raise_for_status()
                d = detail.json()
                headers = await http.get(f"{MAILPIT_URL}/api/v1/message/{m['ID']}/headers")
                headers.raise_for_status()
                header_map = {k.lower(): v for k, v in headers.json().items()}
                language = (header_map.get("content-language") or [None])[0]
                mails.append({
                    "to": [(a.get("Address") or "").lower() for a in (d.get("To") or [])],
                    "subject": d.get("Subject") or "",
                    "text": d.get("Text") or "",
                    "language": language.strip() if isinstance(language, str) else language,
                    "links": _links(d.get("Text") or "", d.get("HTML") or ""),
                    "sent_at": m.get("Created"),
                })
            return mails

    return _outbox


@pytest.fixture
async def user_client(_app: Any, request_link, outbox):
    """`await user_client(email, roles=["client"], locale="hr", name=None)` -> a new
    httpx.AsyncClient logged in through the real login link. Creates the user (or sets
    the roles) with `python -m app.cli create-user`, which skips the whitelist.
    "admin@example.com" gives the seeded admin."""
    opened: list[httpx.AsyncClient] = []

    async def _user_client(email: str, roles: list[str] | None = None, locale: str = "hr", name: str | None = None) -> httpx.AsyncClient:
        roles = ["client"] if roles is None else roles
        if email.strip().lower() != ADMIN_EMAIL:
            args = ["create-user", email, "--roles", ",".join(roles), "--locale", locale]
            if name is not None:
                args += ["--name", name]
            await _run_cli(*args)
        c = _new_client(_app)
        opened.append(c)
        before = len(await outbox(to=email))
        r = await request_link(c, email, locale=locale)
        assert r.status_code == 202, f"user_client: login link request for {email} failed: {r.status_code} {r.text}"
        mails = await outbox(to=email)
        assert len(mails) > before, f"user_client: no login email arrived for {email}"
        assert mails[-1]["links"], f"user_client: the login email for {email} has no link"
        r = await c.post("/api/auth/verify", json={"token": token_from_link(mails[-1]["links"][0])})
        assert r.status_code == 200, f"user_client: verifying the login link for {email} failed: {r.status_code} {r.text}"
        return c

    yield _user_client
    for c in opened:
        await c.aclose()


@pytest.fixture
async def allow(user_client):
    """`await allow("ana@example.com", ...)` adds addresses to the whitelist through the
    admin API, logged in as admin@example.com with a real login link (once per test)."""
    admin: list[httpx.AsyncClient] = []

    async def _allow(*emails: str) -> httpx.Response:
        if not admin:
            admin.append(await user_client(ADMIN_EMAIL))
        r = await admin[0].post("/api/admin/whitelist", json={"emails": list(emails)})
        assert r.status_code == 200, f"allow: adding {emails} to the whitelist failed: {r.status_code} {r.text}"
        return r

    return _allow


class Clock:
    """Moves the time the app sees (`datetime.now(UTC)`, `time.time()`), via time-machine.

    `clock.set("2026-11-21T10:00:00Z")` stops time at that instant; it stays there until
    the next `set` or `advance(minutes=16)`. Without a call, everything runs on real time.
    """

    def __init__(self) -> None:
        self._traveller: time_machine.travel | None = None
        self._coordinates: Any = None

    @staticmethod
    def _parse(when: str | datetime) -> datetime:
        if isinstance(when, datetime):
            dt = when
        else:
            dt = datetime.fromisoformat(when.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    def set(self, when: str | datetime) -> None:
        dest = self._parse(when)
        if self._coordinates is None:
            self._traveller = time_machine.travel(dest, tick=False)
            self._coordinates = self._traveller.start()
        else:
            self._coordinates.move_to(dest, tick=False)

    def advance(self, **delta: float) -> None:
        if self._coordinates is None:
            self.set(datetime.now(timezone.utc))
        self._coordinates.shift(timedelta(**delta))

    def stop(self) -> None:
        if self._traveller is not None:
            self._traveller.stop()
        self._traveller = None
        self._coordinates = None


@pytest.fixture
def clock():
    c = Clock()
    yield c
    c.stop()


@pytest.fixture
def use_scenario() -> Callable[..., Awaitable[None]]:
    """`await use_scenario("small_bathroom")` -> the fake AI answers from backend/tests/fixtures/llm/small_bathroom.yaml."""

    async def _use_scenario(name: str) -> None:
        async with httpx.AsyncClient(timeout=10) as http:
            r = await http.put(f"{LLM_MOCK_URL}/_mock/scenario", json={"name": name})
        assert r.status_code == 200, f"use_scenario({name!r}) failed: {r.status_code} {r.text}"

    return _use_scenario


@pytest.fixture
def llm_calls() -> Callable[[], Awaitable[list[dict[str, Any]]]]:
    """`await llm_calls()` -> requests the fake AI server received since the last reset."""

    async def _llm_calls() -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10) as http:
            r = await http.get(f"{LLM_MOCK_URL}/_mock/calls")
            r.raise_for_status()
            return r.json()

    return _llm_calls


# --------------------------------------------------------------------------- projects and chat


class _StreamingASGITransport(httpx.AsyncBaseTransport):
    """Like httpx.ASGITransport, but hands the response over as soon as the app has sent its
    headers and passes the body on as the app writes it. httpx's own ASGI transport waits for
    the whole body, so an answer that is still running could not be observed."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        raw_path, _, _ = request.url.raw_path.partition(b"?")
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": request.method,
            "headers": [(k.lower(), v) for k, v in request.headers.raw],
            "scheme": request.url.scheme,
            "path": unquote(request.url.path),
            "raw_path": raw_path,
            "query_string": request.url.query,
            "root_path": "",
            "server": (request.url.host, request.url.port or 80),
            "client": ("127.0.0.1", 50000),
        }
        loop = asyncio.get_running_loop()
        started: asyncio.Future[dict[str, Any]] = loop.create_future()
        chunks: asyncio.Queue[bytes | BaseException | None] = asyncio.Queue()
        disconnected = asyncio.Event()
        body_sent = False

        async def receive() -> dict[str, Any]:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await disconnected.wait()
            return {"type": "http.disconnect"}

        async def send(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                if not started.done():
                    started.set_result(message)
            elif message["type"] == "http.response.body":
                if message.get("body"):
                    await chunks.put(message["body"])
                if not message.get("more_body", False):
                    await chunks.put(None)

        async def run() -> None:
            try:
                await self.app(scope, receive, send)
            except BaseException as exc:  # handed to the test, like ASGITransport does
                if not started.done():
                    started.set_exception(exc)
                else:
                    await chunks.put(exc)
            finally:
                if not started.done():
                    started.set_exception(RuntimeError("the app returned without sending a response"))
                await chunks.put(None)

        task = asyncio.create_task(run())

        class _Body(httpx.AsyncByteStream):
            async def __aiter__(self) -> AsyncIterator[bytes]:
                while True:
                    item = await chunks.get()
                    if item is None:
                        return
                    if isinstance(item, BaseException):
                        raise item
                    yield item

            async def aclose(self) -> None:
                disconnected.set()
                if not task.done():
                    try:
                        await asyncio.wait_for(asyncio.shield(task), 30)
                    except BaseException:
                        pass

        start = await started
        return httpx.Response(status_code=start["status"], headers=start.get("headers") or [], stream=_Body())


def _event(sse: ServerSentEvent) -> tuple[str, Any]:
    try:
        data: Any = json.loads(sse.data) if sse.data else None
    except json.JSONDecodeError:
        data = sse.data
    return sse.event, data


class RunningMessage:
    """A chat message whose answer may still be running. `status_code` and `events` hold
    what has arrived so far; `await finish()` reads the rest -> (status_code, events)."""

    def __init__(self, stack: AsyncExitStack, response: httpx.Response, sse: AsyncIterator[ServerSentEvent] | None) -> None:
        self._stack = stack
        self._sse = sse
        self.response = response
        self.status_code = response.status_code
        self.events: list[tuple[str, Any]] = []
        self.finished = sse is None

    async def _first(self) -> None:
        assert self._sse is not None
        try:
            first = await asyncio.wait_for(anext(self._sse), FIRST_EVENT_TIMEOUT_SECONDS)
        except StopAsyncIteration:
            await self._close()
            return
        except TimeoutError:
            await self._close()
            raise AssertionError(f"start_message: no event arrived within {FIRST_EVENT_TIMEOUT_SECONDS}s")
        self.events.append(_event(first))

    async def _close(self) -> None:
        if not self.finished:
            self.finished = True
        await self._stack.aclose()

    async def finish(self) -> tuple[int, list[tuple[str, Any]]]:
        if self._sse is not None and not self.finished:
            try:
                async for sse in self._sse:
                    self.events.append(_event(sse))
            finally:
                self.finished = True
                await self._stack.aclose()
        return self.status_code, self.events


async def _open_message(asgi_app: Any, user: httpx.AsyncClient, project_id: str, text: str, photo_ids: list[str] | None) -> RunningMessage:
    stack = AsyncExitStack()
    http = await stack.enter_async_context(
        httpx.AsyncClient(transport=_StreamingASGITransport(asgi_app), base_url=BASE_URL, cookies=user.cookies, timeout=60)
    )
    body = {"text": text, "photo_ids": list(photo_ids or [])}
    source = await stack.enter_async_context(aconnect_sse(http, "POST", f"/api/projects/{project_id}/messages", json=body))
    response = source.response
    if response.status_code != 200:
        await response.aread()
        await stack.aclose()
        return RunningMessage(stack, response, None)
    content_type = response.headers.get("content-type", "")
    assert content_type.startswith("text/event-stream"), (
        f"a chat message was answered with 200 but content type {content_type!r}, not text/event-stream"
    )
    running = RunningMessage(stack, response, source.aiter_sse())
    await running._first()
    return running


@pytest.fixture
def send_message(_app: Any) -> Callable[..., Awaitable[tuple[int, list[tuple[str, Any]]]]]:
    """`await send_message(ana, project_id, "…", photo_ids=[])` -> (status_code, events): the
    event stream read to the end, as a list of (event, data) with data parsed from JSON.
    For an answer that is not an event stream (409, 422, …) the events are empty."""

    async def _send_message(user: httpx.AsyncClient, project_id: str, text: str, photo_ids: list[str] | None = None) -> tuple[int, list[tuple[str, Any]]]:
        running = await _open_message(_app, user, project_id, text, photo_ids)
        return await running.finish()

    return _send_message


@pytest.fixture
async def start_message(_app: Any):
    """`running = await start_message(ana, project_id, "…", photo_ids=[])` returns as soon as
    the first event has arrived, while the answer is still running; `await running.finish()`
    reads the rest -> (status_code, events). Answers left running are read to the end after the test."""
    opened: list[RunningMessage] = []

    async def _start_message(user: httpx.AsyncClient, project_id: str, text: str, photo_ids: list[str] | None = None) -> RunningMessage:
        running = await _open_message(_app, user, project_id, text, photo_ids)
        opened.append(running)
        return running

    yield _start_message
    for running in opened:
        try:
            await running.finish()
        except Exception:
            pass


@pytest.fixture
def new_project() -> Callable[..., Awaitable[dict[str, Any]]]:
    """`await new_project(ana, title="Kupaonica", city="Zagreb")` -> the project JSON."""

    async def _new_project(user: httpx.AsyncClient, title: str = "Kupaonica", city: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"title": title}
        if city is not None:
            body["city"] = city
        r = await user.post("/api/projects", json=body)
        assert r.status_code == 201, f"new_project: creating {title!r} failed: {r.status_code} {r.text}"
        return r.json()

    return _new_project


_CONTENT_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
    ".heic": "image/heic", ".heif": "image/heif", ".pdf": "application/pdf",
}


@pytest.fixture
def upload_photo() -> Callable[..., Awaitable[httpx.Response]]:
    """`await upload_photo(ana, project_id, "bathroom.jpg")` -> the response. The file comes
    from backend/tests/fixtures/files/; with `content=b"…"` those bytes are sent under that name."""

    async def _upload_photo(user: httpx.AsyncClient, project_id: str, name: str, content: bytes | None = None) -> httpx.Response:
        data = (FILES_DIR / name).read_bytes() if content is None else content
        content_type = _CONTENT_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")
        return await user.post(f"/api/projects/{project_id}/photos", files={"file": (name, data, content_type)})

    return _upload_photo


@pytest.fixture
def pdf_text() -> Callable[[bytes], str]:
    """`pdf_text(response.content)` -> the PDF's text, all pages, with runs of white space
    (line breaks included) shown as one space."""

    def _pdf_text(data: bytes) -> str:
        reader = PdfReader(BytesIO(data))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return " ".join(text.split())

    return _pdf_text

