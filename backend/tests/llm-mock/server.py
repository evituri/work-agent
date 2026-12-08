"""Fake AI server for the test stack.

Answers like the Anthropic Messages API (`POST /v1/messages`, normal and streaming)
from a scenario file in `backend/tests/fixtures/llm/<name>.yaml`, so the app's real Claude
adapter talks to it without knowing.

Control API (used by the test helpers, never by the app):

    GET  /_mock/health                       -> {"status": "ok"}
    PUT  /_mock/scenario  {"name": "x"}        -> answer from fixtures/llm/x.yaml from now on
    GET  /_mock/calls                        -> every request since the last reset, with the step that answered it
    POST /_mock/reset                        -> forget the scenario and the recorded calls

Matching: each request to the model uses one step; the first step not yet used
(or marked `repeat: true`) whose `match` fits answers it. All match keys are optional:

    tool               the request offers a tool with this name
    last_user_contains the latest user message contains this text (case-insensitive)
    schema             the request asks for structured output whose JSON Schema `title` is this
    system_contains    the system prompt contains this text (case-insensitive)

If nothing fits, or no scenario is set, the request fails with HTTP 400 and the
request is still recorded (with `"step": null`), so the test shows what had no answer.
Every request is recorded in full (system prompt, messages with their images, tools).

A step's `respond` may also say:

    delay_ms           answer slowly: a streamed answer sends its first piece, then waits this
                       long before the rest; a normal answer waits this long before answering
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import yaml

FIXTURES_DIR = Path(os.environ.get("LLM_FIXTURES_DIR", "/fixtures/llm"))
PORT = int(os.environ.get("PORT", "9000"))
MATCH_KEYS = {"tool", "last_user_contains", "schema", "system_contains"}
CONTENT_KEYS = {"text", "tool_calls", "json"}
RESPOND_KEYS = CONTENT_KEYS | {"delay_ms"}
STREAM_CHUNK = 24  # characters per streamed delta


class State:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.scenario_name: str | None = None
        self.steps: list[dict[str, Any]] = []
        self.used: set[int] = set()
        self.calls: list[dict[str, Any]] = []
        self.counter = 0

    def next_id(self) -> int:
        self.counter += 1
        return self.counter


STATE = State()


# --------------------------------------------------------------------------- scenarios


def load_scenario(name: str) -> list[dict[str, Any]]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(f"invalid scenario name {name!r}")
    path = FIXTURES_DIR / f"{name}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"scenario file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError(f"{path}: 'steps' must be a non-empty list")
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"{path}: step {i} must be a mapping")
        unknown = set(step) - {"match", "respond", "repeat"}
        if unknown:
            raise ValueError(f"{path}: step {i} has unknown keys {sorted(unknown)}")
        match = step.get("match") or {}
        if set(match) - MATCH_KEYS:
            raise ValueError(f"{path}: step {i} has unknown match keys {sorted(set(match) - MATCH_KEYS)}")
        respond = step.get("respond")
        if not isinstance(respond, dict) or not (set(respond) & CONTENT_KEYS):
            raise ValueError(f"{path}: step {i} needs 'respond' with one of {sorted(CONTENT_KEYS)}")
        if set(respond) - RESPOND_KEYS:
            raise ValueError(f"{path}: step {i} has unknown respond keys {sorted(set(respond) - RESPOND_KEYS)}")
        delay = respond.get("delay_ms", 0)
        if not isinstance(delay, int) or isinstance(delay, bool) or delay < 0:
            raise ValueError(f"{path}: step {i}: delay_ms must be a whole number of milliseconds")
    return steps


# --------------------------------------------------------------------------- request inspection


def _text_of(content: Any) -> str:
    """Text of a message content (string or list of blocks), tool results included."""
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            parts.append(str(block.get("text", "")))
        elif block.get("type") == "tool_result":
            parts.append(_text_of(block.get("content", "")))
    return "\n".join(parts)


def last_user_text(body: dict[str, Any]) -> str:
    for message in reversed(body.get("messages") or []):
        if message.get("role") == "user":
            return _text_of(message.get("content"))
    return ""


def system_text(body: dict[str, Any]) -> str:
    return _text_of(body.get("system") or "")


def tool_names(body: dict[str, Any]) -> list[str]:
    return [t.get("name") for t in body.get("tools") or [] if isinstance(t, dict)]


def structured_format(body: dict[str, Any]) -> dict[str, Any] | None:
    """The structured-output format the request asks for, if any."""
    fmt = (body.get("output_config") or {}).get("format") or body.get("output_format")
    return fmt if isinstance(fmt, dict) else None


def forced_tool(body: dict[str, Any]) -> dict[str, Any] | None:
    choice = body.get("tool_choice") or {}
    if choice.get("type") == "tool":
        for tool in body.get("tools") or []:
            if tool.get("name") == choice.get("name"):
                return tool
    return None


def schema_titles(body: dict[str, Any]) -> list[str]:
    titles: list[str] = []
    fmt = structured_format(body)
    if fmt:
        schema = fmt.get("schema") or {}
        if schema.get("title"):
            titles.append(schema["title"])
        if fmt.get("name"):
            titles.append(fmt["name"])
    tool = forced_tool(body)
    if tool and (tool.get("input_schema") or {}).get("title"):
        titles.append(tool["input_schema"]["title"])
    return titles


def step_fits(match: dict[str, Any], body: dict[str, Any]) -> bool:
    if "tool" in match and match["tool"] not in tool_names(body):
        return False
    if "last_user_contains" in match and str(match["last_user_contains"]).lower() not in last_user_text(body).lower():
        return False
    if "schema" in match and match["schema"] not in schema_titles(body):
        return False
    if "system_contains" in match and str(match["system_contains"]).lower() not in system_text(body).lower():
        return False
    return True


# --------------------------------------------------------------------------- responses


def build_message(body: dict[str, Any], respond: dict[str, Any], msg_id: int) -> dict[str, Any]:
    content: list[dict[str, Any]] = []
    if respond.get("text") is not None:
        content.append({"type": "text", "text": str(respond["text"])})
    if "json" in respond:
        tool = forced_tool(body)
        if tool is not None and structured_format(body) is None:
            content.append({"type": "tool_use", "id": f"toolu_mock_{msg_id}_json", "name": tool["name"], "input": respond["json"]})
        else:
            content.append({"type": "text", "text": json.dumps(respond["json"], ensure_ascii=False)})
    for i, call in enumerate(respond.get("tool_calls") or []):
        content.append({"type": "tool_use", "id": f"toolu_mock_{msg_id}_{i}", "name": call["name"], "input": call.get("input") or {}})
    stop_reason = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
    output_tokens = max(1, sum(len(json.dumps(b, ensure_ascii=False)) for b in content) // 4)
    return {
        "id": f"msg_mock_{msg_id}",
        "type": "message",
        "role": "assistant",
        "model": body.get("model", "mock"),
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": max(1, len(json.dumps(body)) // 4), "output_tokens": output_tokens},
    }


def _chunks(text: str) -> list[str]:
    return [text[i : i + STREAM_CHUNK] for i in range(0, len(text), STREAM_CHUNK)] or [""]


def stream_events(message: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    start = dict(message, content=[], stop_reason=None, usage=dict(message["usage"], output_tokens=1))
    events: list[tuple[str, dict[str, Any]]] = [("message_start", {"type": "message_start", "message": start}), ("ping", {"type": "ping"})]
    for index, block in enumerate(message["content"]):
        if block["type"] == "text":
            events.append(("content_block_start", {"type": "content_block_start", "index": index, "content_block": {"type": "text", "text": ""}}))
            for part in _chunks(block["text"]):
                events.append(("content_block_delta", {"type": "content_block_delta", "index": index, "delta": {"type": "text_delta", "text": part}}))
        else:
            events.append(("content_block_start", {"type": "content_block_start", "index": index, "content_block": {"type": "tool_use", "id": block["id"], "name": block["name"], "input": {}}}))
            for part in _chunks(json.dumps(block["input"], ensure_ascii=False)):
                events.append(("content_block_delta", {"type": "content_block_delta", "index": index, "delta": {"type": "input_json_delta", "partial_json": part}}))
        events.append(("content_block_stop", {"type": "content_block_stop", "index": index}))
    events.append(("message_delta", {"type": "message_delta", "delta": {"stop_reason": message["stop_reason"], "stop_sequence": None}, "usage": {"output_tokens": message["usage"]["output_tokens"]}}))
    events.append(("message_stop", {"type": "message_stop"}))
    return events


# --------------------------------------------------------------------------- HTTP


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "llm-mock"

    def log_message(self, fmt: str, *args: Any) -> None:  # one line per request on stdout
        sys.stdout.write("llm-mock: " + (fmt % args) + "\n")
        sys.stdout.flush()

    # helpers
    def _read_json(self) -> Any:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        return json.loads(raw) if raw else {}

    def _send_json(self, status: int, payload: Any) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _api_error(self, status: int, kind: str, message: str) -> None:
        self._send_json(status, {"type": "error", "error": {"type": kind, "message": message}})

    def _path(self) -> str:
        return self.path.split("?", 1)[0].rstrip("/")

    # routes
    def do_GET(self) -> None:
        path = self._path()
        if path == "/_mock/health":
            self._send_json(200, {"status": "ok"})
        elif path == "/_mock/calls":
            with STATE.lock:
                self._send_json(200, list(STATE.calls))
        else:
            self._api_error(404, "not_found_error", f"llm-mock: no route GET {path}")

    def do_PUT(self) -> None:
        path = self._path()
        if path != "/_mock/scenario":
            self._api_error(404, "not_found_error", f"llm-mock: no route PUT {path}")
            return
        try:
            payload = self._read_json()
            name = str(payload.get("name", ""))
            steps = load_scenario(name)
        except FileNotFoundError as exc:
            self._send_json(404, {"error": str(exc)})
            return
        except (ValueError, yaml.YAMLError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": str(exc)})
            return
        with STATE.lock:
            STATE.scenario_name, STATE.steps, STATE.used = name, steps, set()
        self._send_json(200, {"name": name, "steps": len(steps)})

    def do_POST(self) -> None:
        path = self._path()
        if path == "/_mock/reset":
            with STATE.lock:
                STATE.reset()
            self._send_json(200, {"status": "reset"})
        elif path.endswith("/v1/messages"):
            self._messages()
        else:
            self._api_error(404, "not_found_error", f"llm-mock: no route POST {path}")

    def _messages(self) -> None:
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            self._api_error(400, "invalid_request_error", "llm-mock: body is not JSON")
            return
        with STATE.lock:
            chosen = None
            for index, step in enumerate(STATE.steps):
                if (index not in STATE.used or step.get("repeat")) and step_fits(step.get("match") or {}, body):
                    chosen = index
                    break
            if chosen is not None and not STATE.steps[chosen].get("repeat"):
                STATE.used.add(chosen)
            msg_id = STATE.next_id()
            STATE.calls.append({"path": self.path, "scenario": STATE.scenario_name, "step": chosen, "stream": bool(body.get("stream")), "request": body})
            respond = STATE.steps[chosen]["respond"] if chosen is not None else None
            scenario = STATE.scenario_name

        if respond is None:
            reason = "no scenario is set" if scenario is None else f"no unused step of scenario '{scenario}' matches"
            summary = {
                "tools": tool_names(body),
                "schema_titles": schema_titles(body),
                "system": system_text(body)[:300],
                "last_user": last_user_text(body)[:300],
            }
            self._api_error(400, "invalid_request_error", f"llm-mock: {reason} this request: {json.dumps(summary, ensure_ascii=False)}")
            return

        delay = respond.get("delay_ms", 0) / 1000
        message = build_message(body, respond, msg_id)
        if not body.get("stream"):
            time.sleep(delay)
            self._send_json(200, message)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        events = stream_events(message)
        # A slow answer pauses after its first piece (or right after the start if it has none).
        pause_after = next((i for i, (event, _) in enumerate(events) if event == "content_block_delta"), 0)
        for index, (event, data) in enumerate(events):
            chunk = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
            self.wfile.write(f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n")
            self.wfile.flush()
            if delay and index == pause_after:
                time.sleep(delay)
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    print(f"llm-mock listening on :{PORT}, scenarios in {FIXTURES_DIR}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
