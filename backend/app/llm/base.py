"""The interface the app depends on. The provider is chosen by configuration (LLM_PROVIDER)
and injected with `app.deps.get_llm_provider`."""

from collections.abc import AsyncIterator
from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.llm.types import ChatEvent, ChatResult, Message, ToolSpec

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    name: str

    async def chat(self, messages: list[Message], tools: list[ToolSpec], system: str) -> ChatResult: ...

    def stream_chat(self, messages: list[Message], tools: list[ToolSpec], system: str) -> AsyncIterator[ChatEvent]: ...

    async def structured(self, messages: list[Message], schema: type[T], system: str) -> T: ...


def build_provider(provider: str, model: str) -> LLMProvider:
    if provider == "claude":
        from app.llm.adapters.claude import ClaudeProvider

        return ClaudeProvider(model=model)
    raise ValueError(f"Unknown LLM_PROVIDER {provider!r}")
