"""The intake chat: streamed answers, failures, limits and one answer at a time."""

ANA = "ana@example.com"


def deltas(events) -> str:
    return "".join(data["text"] for event, data in events if event == "delta")


def field_codes(response) -> list[tuple[str, str]]:
    body = response.json()["error"]
    assert body["code"] == "validation_error", body
    return [(f["field"], f["code"]) for f in body["details"]["fields"]]


async def test_the_agents_answer_is_streamed_and_saved(user_client, new_project, use_scenario, send_message):
    # Given Ana has a project
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    await use_scenario("ceiling_question")

    # When Ana writes "Želim renovirati kupaonicu, 250 x 180 cm"
    status, events = await send_message(ana, project["id"], "Želim renovirati kupaonicu, 250 x 180 cm")

    # Then the answer is an event stream of text pieces ending with done
    assert status == 200
    assert events, "the stream had no events"
    assert events[-1][0] == "done", events
    pieces = [event for event, _ in events[:-1]]
    assert pieces and set(pieces) == {"delta"}, events
    assert deltas(events) == "Koliko je visok strop?"

    # And the chat history holds Ana's message and the agent's answer, in that order
    r = await ana.get(f"/api/projects/{project['id']}/messages")
    assert r.status_code == 200
    items = r.json()["items"]
    assert [(m["role"], m["text"]) for m in items] == [
        ("user", "Želim renovirati kupaonicu, 250 x 180 cm"),
        ("assistant", "Koliko je visok strop?"),
    ]


async def test_a_failed_answer_changes_nothing(user_client, new_project, use_scenario, send_message):
    # Given Ana has a project with no packages
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    pid = project["id"]
    await use_scenario("failed_answer")

    # When Ana writes a message, the agent creates a package and then the AI fails
    status, events = await send_message(ana, pid, "Trebam novu keramiku u kupaonici.")

    # Then the stream ends with error ai_failed
    assert status == 200
    assert events[-1] == ("error", {"code": "ai_failed"}), events

    # And Ana's message is saved, no answer is saved, and the project still has no packages
    r = await ana.get(f"/api/projects/{pid}/messages")
    assert [(m["role"], m["text"]) for m in r.json()["items"]] == [("user", "Trebam novu keramiku u kupaonici.")]
    r = await ana.get(f"/api/projects/{pid}/packages")
    assert r.json()["items"] == []

    # When Ana writes again and the AI answers normally
    status, events = await send_message(ana, pid, "Što još trebate od mene?")

    # Then the answer arrives and is saved
    assert status == 200
    assert events[-1][0] == "done", events
    assert deltas(events) == "Možete li poslati fotografiju?"
    r = await ana.get(f"/api/projects/{pid}/messages")
    items = r.json()["items"]
    assert (items[-2]["role"], items[-2]["text"]) == ("user", "Što još trebate od mene?")
    assert (items[-1]["role"], items[-1]["text"]) == ("assistant", "Možete li poslati fotografiju?")


async def test_the_agent_stops_after_8_model_requests(user_client, new_project, use_scenario, send_message, llm_calls):
    # Given the AI keeps calling a tool on every request
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    await use_scenario("endless_tool_calls")
    before = (await ana.get(f"/api/projects/{project['id']}/panel")).json()["open_questions"]

    # When Ana writes a message
    status, events = await send_message(ana, project["id"], "Kupaonica je mala.")

    # Then the stream ends with error ai_loop_limit
    assert status == 200
    assert events[-1] == ("error", {"code": "ai_loop_limit"}), events

    # And the AI received exactly 8 requests, and the open questions are unchanged
    assert len(await llm_calls()) == 8
    r = await ana.get(f"/api/projects/{project['id']}/panel")
    assert r.json()["open_questions"] == before


async def test_invalid_messages_never_reach_the_ai(user_client, new_project, llm_calls):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    url = f"/api/projects/{project['id']}/messages"

    # When Ana sends an empty message, then one of 4,001 characters
    empty = await ana.post(url, json={"text": ""})
    too_long = await ana.post(url, json={"text": "a" * 4001})

    # Then the answers are 422 with field codes required and too_long
    assert empty.status_code == 422
    assert ("text", "required") in field_codes(empty)
    assert too_long.status_code == 422
    assert ("text", "too_long") in field_codes(too_long)

    # And the AI received no request
    assert await llm_calls() == []


async def test_one_answer_at_a_time(user_client, new_project, use_scenario, start_message, send_message, llm_calls):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    pid = project["id"]
    await use_scenario("slow_answer")

    # Given the agent is still answering Ana's first message
    first = await start_message(ana, pid, "Kupaonica je 250 x 180 cm.")
    assert first.status_code == 200
    assert not first.finished

    # When Ana sends a second message
    r = await ana.post(f"/api/projects/{pid}/messages", json={"text": "I strop je visok 260 cm."})

    # Then the answer is 409 agent_working and the AI received only the first request
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "agent_working"
    assert len(await llm_calls()) == 1

    # And once the first answer has ended, messages are accepted again
    status, events = await first.finish()
    assert status == 200 and events[-1][0] == "done", events
    status, events = await send_message(ana, pid, "I strop je visok 260 cm.")
    assert status == 200
    assert events[-1][0] == "done", events
