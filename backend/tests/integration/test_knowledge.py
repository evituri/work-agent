"""Knowledge files: every *.md in the knowledge folder is part of the agent's instructions."""

ANA = "ana@example.com"
# The line in backend/tests/fixtures/knowledge/, the test stack's knowledge folder.
KNOWLEDGE_LINE = "Hidroizolacija ide prije pločica."


def system_text(request) -> str:
    system = request.get("system") or ""
    if isinstance(system, str):
        return system
    return "\n".join(block.get("text", "") for block in system if isinstance(block, dict))


async def test_knowledge_files_reach_the_agent(user_client, new_project, use_scenario, send_message, llm_calls):
    # Given the knowledge folder has a file with the line "Hidroizolacija ide prije pločica."
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    await use_scenario("short_reply")

    # When Ana writes a message
    status, events = await send_message(ana, project["id"], "Želim obnoviti kupaonicu.")
    assert status == 200 and events[-1][0] == "done", events

    # Then the instructions in the request to the AI contain that line
    calls = await llm_calls()
    assert calls, "the AI received no request"
    assert KNOWLEDGE_LINE in system_text(calls[0]["request"])
