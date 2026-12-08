"""The Claude adapter against the fake AI server, scenario adapter.

These checks also guard SDK upgrades and future adapters: text, tool call (plain and
streamed) and structured answer.
"""

import pytest
from pydantic import BaseModel

from app.llm.adapters.claude import ClaudeProvider
from app.llm.types import ChatResult, Done, LLMError, Message, TextDelta, ToolCallEvent, ToolResult, ToolSpec

ECHO = ToolSpec(
    name="echo",
    description="Echoes a value.",
    input_schema={
        "type": "object",
        "properties": {"value": {"type": "string"}, "count": {"type": "integer"}},
        "required": ["value"],
    },
)


class AdapterAnswer(BaseModel):
    answer: str
    confidence: float


@pytest.fixture
def provider() -> ClaudeProvider:
    return ClaudeProvider(model="claude-opus-5-5")


async def test_chat_returns_text(provider, use_scenario, llm_calls):
    await use_scenario("adapter")
    result = await provider.chat([Message.user("Bok")], [], system="[adapter:text] Odgovori.")

    assert result.text == "Dobar dan! Kako vam mogu pomoći?"
    assert result.tool_calls == []
    assert result.stop_reason == "end_turn"

    calls = await llm_calls()
    assert len(calls) == 1
    request = calls[0]["request"]
    assert request["model"] == "claude-opus-5-5"
    assert request["messages"] == [{"role": "user", "content": [{"type": "text", "text": "Bok"}]}]
    assert "[adapter:text]" in str(request["system"])


async def test_chat_returns_tool_call_and_sends_results_back(provider, use_scenario, llm_calls):
    await use_scenario("adapter")
    system = "[adapter:tool] Use the echo tool."
    result = await provider.chat([Message.user("ping")], [ECHO], system=system)

    assert result.text == "Pozivam alat."
    assert result.stop_reason == "tool_use"
    assert [(c.name, c.input) for c in result.tool_calls] == [("echo", {"value": "pong", "count": 2})]

    # The next turn: the model's own turn plus the tool result.
    call = result.tool_calls[0]
    follow_up = [
        Message.user("ping"),
        result.as_message(),
        Message(role="user", content=[ToolResult(tool_call_id=call.id, content="pong pong")]),
    ]
    await provider.chat(follow_up, [ECHO], system=system)

    calls = await llm_calls()
    assert len(calls) == 2
    first, second = calls[0]["request"], calls[1]["request"]
    assert [t["name"] for t in first["tools"]] == ["echo"]
    assert first["tools"][0]["input_schema"] == ECHO.input_schema
    assert second["messages"][1]["role"] == "assistant"
    assert {"type": "tool_use", "id": call.id, "name": "echo", "input": {"value": "pong", "count": 2}} in second["messages"][1]["content"]
    assert second["messages"][2]["content"] == [
        {"type": "tool_result", "tool_use_id": call.id, "content": "pong pong", "is_error": False}
    ]


async def test_stream_chat_yields_text_tool_call_and_result(provider, use_scenario, llm_calls):
    await use_scenario("adapter")
    events = [e async for e in provider.stream_chat([Message.user("ping")], [ECHO], system="[adapter:tool]")]

    text = "".join(e.text for e in events if isinstance(e, TextDelta))
    assert text == "Pozivam alat."
    tool_events = [e for e in events if isinstance(e, ToolCallEvent)]
    assert [(e.call.name, e.call.input) for e in tool_events] == [("echo", {"value": "pong", "count": 2})]
    assert isinstance(events[-1], Done)
    final: ChatResult = events[-1].result
    assert final.text == "Pozivam alat."
    assert final.tool_calls[0].input == {"value": "pong", "count": 2}

    calls = await llm_calls()
    assert calls[0]["stream"] is True


async def test_structured_returns_validated_model(provider, use_scenario, llm_calls):
    await use_scenario("adapter")
    answer = await provider.structured([Message.user("ping?")], AdapterAnswer, system="Answer.")

    assert isinstance(answer, AdapterAnswer)
    assert answer == AdapterAnswer(answer="pong", confidence=0.9)

    request = (await llm_calls())[0]["request"]
    schema = request["output_config"]["format"]["schema"]
    assert schema["title"] == "AdapterAnswer"
    assert schema["additionalProperties"] is False


async def test_unanswered_request_raises_llm_error(provider, use_scenario):
    await use_scenario("adapter")
    # No step of the scenario matches this request, so the fake server returns an error.
    with pytest.raises(LLMError):
        await provider.chat([Message.user("hello")], [], system="no marker")
