"""The project panel: facts with their source, and open questions, written by the agent."""

ANA = "ana@example.com"


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(block.get("text", "") for block in content or [] if isinstance(block, dict))


def tool_result(calls, name: str, **expected_input) -> str | None:
    """Text of the result the app sent back for the model's `name` tool call whose input has
    these values, or None if no request carried one."""
    for call in calls:
        uses = {}
        for message in call["request"].get("messages") or []:
            content = message.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and block.get("name") == name:
                    if all((block.get("input") or {}).get(k) == v for k, v in expected_input.items()):
                        uses[block["id"]] = block
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in uses:
                    return text_of(block.get("content"))
    return None


def fact(panel, key):
    found = [f for f in panel["facts"] if f["key"] == key]
    assert len(found) == 1, panel
    return found[0]


async def test_the_agent_fills_the_panel(user_client, new_project, use_scenario, send_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    await use_scenario("bathroom_dimensions")

    # When Ana writes "Kupaonica je 250 x 180 cm"
    status, events = await send_message(ana, project["id"], "Kupaonica je 250 x 180 cm")
    assert status == 200

    # Then the panel has the facts bathroom_length "250 cm" and bathroom_width "180 cm", both
    # stated by client, and the open question "Koliko je visok strop?"
    r = await ana.get(f"/api/projects/{project['id']}/panel")
    assert r.status_code == 200
    panel = r.json()
    length = fact(panel, "bathroom_length")
    width = fact(panel, "bathroom_width")
    assert (length["value"], length["source"]) == ("250 cm", "stated_by_client")
    assert (width["value"], width["source"]) == ("180 cm", "stated_by_client")
    assert panel["open_questions"] == ["Koliko je visok strop?"]

    # And the stream contained a panel event before done
    names = [event for event, _ in events]
    assert names[-1] == "done", events
    assert "panel" in names[:-1], events


async def test_a_photo_estimate_never_replaces_the_clients_value(user_client, new_project, use_scenario, send_message, upload_photo, llm_calls):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    pid = project["id"]
    await use_scenario("photo_estimate")

    # Given the fact floor_area is "4,5 m²", stated by client
    status, events = await send_message(ana, pid, "Pod kupaonice ima 4,5 m².")
    assert status == 200 and events[-1][0] == "done", events
    floor = fact((await ana.get(f"/api/projects/{pid}/panel")).json(), "floor_area")
    assert (floor["value"], floor["source"]) == ("4,5 m²", "stated_by_client")

    # When Ana sends a photo and the agent sets floor_area to "5 m²", estimated from photos
    r = await upload_photo(ana, pid, "bathroom.jpg")
    assert r.status_code == 201
    status, events = await send_message(ana, pid, "Evo fotografije poda.", photo_ids=[r.json()["id"]])
    assert status == 200 and events[-1][0] == "done", events

    # Then floor_area is still "4,5 m²", stated by client
    floor = fact((await ana.get(f"/api/projects/{pid}/panel")).json(), "floor_area")
    assert (floor["value"], floor["source"]) == ("4,5 m²", "stated_by_client")

    # And the agent was told its value was not applied (client_value_kept)
    result = tool_result(await llm_calls(), "set_fact", key="floor_area", source="estimated_from_photos")
    assert result is not None, "no request carried the result of the estimated set_fact call"
    assert "client_value_kept" in result
