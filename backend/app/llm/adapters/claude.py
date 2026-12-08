"""Claude adapter: the only module that imports the Anthropic SDK.

The client is created with no arguments (`AsyncAnthropic()`): the SDK finds credentials and the
base URL itself (an `ant auth login` profile under ANTHROPIC_CONFIG_DIR in development, Workload
Identity Federation variables in production, ANTHROPIC_BASE_URL when set).
"""

from collections.abc import AsyncIterator
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from app.llm.types import (
    ChatEvent,
    ChatResult,
    Done,
    ImagePart,
    LLMError,
    Message,
    StopReason,
    TextDelta,
    TextPart,
    ToolCall,
    ToolCallEvent,
    ToolResult,
    ToolSpec,
)

T = TypeVar("T", bound=BaseModel)

PROVIDER = "claude"
MAX_TOKENS = 16000  # non-streaming requests
MAX_TOKENS_STREAM = 64000
# Server-side fallback: if the model declines a request, the API retries it on a suitable model.
BETAS = ["server-side-fallback-2026-07-01"]
FALLBACKS = "default"

_STOP_REASONS: dict[str, StopReason] = {
    "end_turn": "end_turn",
    "stop_sequence": "end_turn",
    "tool_use": "tool_use",
    "max_tokens": "max_tokens",
    "refusal": "refusal",
}


def _part_to_block(part: TextPart | ImagePart | ToolCall | ToolResult) -> dict[str, Any]:
    if isinstance(part, TextPart):
        return {"type": "text", "text": part.text}
    if isinstance(part, ImagePart):
        return {"type": "image", "source": {"type": "base64", "media_type": part.media_type, "data": part.data}}
    if isinstance(part, ToolCall):
        return {"type": "tool_use", "id": part.id, "name": part.name, "input": part.input}
    return {"type": "tool_result", "tool_use_id": part.tool_call_id, "content": part.content, "is_error": part.is_error}


def to_claude_messages(messages: list[Message]) -> list[dict[str, Any]]:
    result = []
    for m in messages:
        if m.role == "assistant" and m.provider == PROVIDER and m.provider_content:
            # The model's own turn, sent back unchanged (keeps thinking blocks valid).
            result.append({"role": "assistant", "content": m.provider_content})
        else:
            result.append({"role": m.role, "content": [_part_to_block(p) for p in m.content]})
    return result


def to_claude_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]


def from_claude_message(message: Any) -> ChatResult:
    texts: list[str] = []
    calls: list[ToolCall] = []
    for block in message.content:
        if block.type == "text":
            texts.append(block.text)
        elif block.type == "tool_use":
            calls.append(ToolCall(id=block.id, name=block.name, input=dict(block.input or {})))
    return ChatResult(
        text="".join(texts),
        tool_calls=calls,
        stop_reason=_STOP_REASONS.get(message.stop_reason or "", "other"),
        provider=PROVIDER,
        provider_content=[block.model_dump(mode="json", exclude_none=True) for block in message.content],
    )


class ClaudeProvider:
    name = PROVIDER

    def __init__(self, model: str) -> None:
        self.model = model
        self._client: anthropic.AsyncAnthropic | None = None

    @property
    def client(self) -> anthropic.AsyncAnthropic:
        # Created on first use, so the app starts even before `ant auth login` was run.
        if self._client is None:
            self._client = anthropic.AsyncAnthropic()
        return self._client

    def _params(self, messages: list[Message], tools: list[ToolSpec], system: str, max_tokens: int) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": to_claude_messages(messages),
            "betas": BETAS,
            "fallbacks": FALLBACKS,
        }
        if tools:
            params["tools"] = to_claude_tools(tools)
        return params

    async def chat(self, messages: list[Message], tools: list[ToolSpec], system: str) -> ChatResult:
        try:
            response = await self.client.beta.messages.create(**self._params(messages, tools, system, MAX_TOKENS))
        except anthropic.APIError as exc:
            raise LLMError(f"Claude request failed: {exc}") from exc
        return from_claude_message(response)

    async def stream_chat(self, messages: list[Message], tools: list[ToolSpec], system: str) -> AsyncIterator[ChatEvent]:
        params = self._params(messages, tools, system, MAX_TOKENS_STREAM)
        try:
            async with self.client.beta.messages.stream(**params) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield TextDelta(text=event.text)
                    elif event.type == "content_block_stop" and event.content_block.type == "tool_use":
                        block = event.content_block
                        yield ToolCallEvent(call=ToolCall(id=block.id, name=block.name, input=dict(block.input or {})))
                final = await stream.get_final_message()
        except anthropic.APIError as exc:
            raise LLMError(f"Claude request failed: {exc}") from exc
        yield Done(result=from_claude_message(final))

    async def structured(self, messages: list[Message], schema: type[T], system: str) -> T:
        try:
            response = await self.client.beta.messages.parse(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=to_claude_messages(messages),
                output_format=schema,
                betas=BETAS,
                fallbacks=FALLBACKS,
            )
        except anthropic.APIError as exc:
            raise LLMError(f"Claude request failed: {exc}") from exc
        except ValidationError as exc:
            raise LLMError(f"Claude's answer does not fit {schema.__name__}: {exc}") from exc
        if response.stop_reason == "refusal":
            raise LLMError("Claude declined the request")
        parsed = response.parsed_output
        if parsed is None:
            raise LLMError(f"Claude returned no {schema.__name__}")
        # Our own schema validates the answer before anything uses it.
        return schema.model_validate(parsed.model_dump() if isinstance(parsed, BaseModel) else parsed)
