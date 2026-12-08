"""Provider-neutral message, tool and result types. Adapters translate them to and from
each vendor's format."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


class TextPart(BaseModel):
    type: Literal["text"] = "text"
    text: str


class ImagePart(BaseModel):
    type: Literal["image"] = "image"
    media_type: Literal["image/jpeg", "image/png", "image/gif", "image/webp"]
    data: str  # base64


class ToolCall(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    id: str
    name: str
    input: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    tool_call_id: str
    content: str
    is_error: bool = False


Part = Annotated[TextPart | ImagePart | ToolCall | ToolResult, Field(discriminator="type")]


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: list[Part]
    # An assistant turn may carry the provider's raw content (e.g. thinking blocks), which the
    # same provider's adapter sends back unchanged. Other providers use `content`.
    provider: str | None = None
    provider_content: list[dict[str, Any]] | None = None

    @classmethod
    def user(cls, text: str) -> "Message":
        return cls(role="user", content=[TextPart(text=text)])

    @classmethod
    def assistant(cls, text: str) -> "Message":
        return cls(role="assistant", content=[TextPart(text=text)])


class ToolSpec(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


StopReason = Literal["end_turn", "tool_use", "max_tokens", "refusal", "other"]


class ChatResult(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    stop_reason: StopReason = "end_turn"
    provider: str | None = None
    provider_content: list[dict[str, Any]] | None = None

    def as_message(self) -> Message:
        """The model's turn, to append to the conversation before sending tool results."""
        parts: list[TextPart | ToolCall] = []
        if self.text:
            parts.append(TextPart(text=self.text))
        parts.extend(self.tool_calls)
        return Message(role="assistant", content=list(parts), provider=self.provider,
                       provider_content=self.provider_content)


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolCallEvent(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    call: ToolCall


class Done(BaseModel):
    type: Literal["done"] = "done"
    result: ChatResult


ChatEvent = Annotated[TextDelta | ToolCallEvent | Done, Field(discriminator="type")]


class LLMError(Exception):
    """The model call failed (provider error, refusal, or an answer that does not fit the schema)."""
