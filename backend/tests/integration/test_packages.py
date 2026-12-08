"""Work package documents: written and edited by the agent, edited by the client, with versions."""

ANA = "ana@example.com"
CLOSET_MESSAGE = "Treba mi i ugradbeni ormar u hodniku"
# What the agent writes in the scenario "closet_package" (backend/tests/fixtures/llm/closet_package.yaml).
CLOSET_CONTENT = """## Opseg radova
- Izrada i montaža ugradbenog ormara u hodniku, od poda do stropa
- Klizna vrata

## Nije uključeno
- Bojanje zidova hodnika

## Količine
- širina 180 cm (naveo klijent)
- dubina 60 cm (procjena s fotografija)

## Materijali
- Iverica i okov: nabavlja izvođač

## Otvorena pitanja
- Kolika je visina stropa u hodniku?
"""
NO_HANDLES = "- Bez ručki (push-to-open)"


def with_no_handles(content: str) -> str:
    """The content with the client's added line under the closet's scope."""
    assert "- Klizna vrata\n" in content
    return content.replace("- Klizna vrata\n", f"- Klizna vrata\n{NO_HANDLES}\n", 1)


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


def strings(value) -> list[str]:
    """Every string inside a JSON value (keys left out)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    return []


def request_text(call) -> str:
    """All the text of one request to the AI: system prompt, messages, tool results."""
    return "\n".join(strings(call["request"]))


async def closet_package(ana, project_id, use_scenario, send_message) -> dict:
    """The agent writes the package "Ugradbeni ormar" (version 1); returns it with its content."""
    await use_scenario("closet_package")
    status, events = await send_message(ana, project_id, CLOSET_MESSAGE)
    assert status == 200 and events[-1][0] == "done", events
    items = (await ana.get(f"/api/projects/{project_id}/packages")).json()["items"]
    closet = [p for p in items if p["title"] == "Ugradbeni ormar"]
    assert len(closet) == 1, items
    r = await ana.get(f"/api/packages/{closet[0]['id']}")
    assert r.status_code == 200
    return r.json()


async def save(ana, package, content, base_version=None, title=None):
    return await ana.put(
        f"/api/packages/{package['id']}",
        json={
            "base_version": package["version"] if base_version is None else base_version,
            "title": package["title"] if title is None else title,
            "content": content,
        },
    )


async def test_the_agent_writes_a_work_package(user_client, new_project, use_scenario, send_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]
    await use_scenario("closet_package")

    # When Ana writes "Treba mi i ugradbeni ormar u hodniku"
    status, events = await send_message(ana, pid, "Treba mi i ugradbeni ormar u hodniku")
    assert status == 200 and events[-1][0] == "done", events

    # Then the project has a package "Ugradbeni ormar", version 1 by ai, with the content the agent wrote
    r = await ana.get(f"/api/projects/{pid}/packages")
    assert r.status_code == 200
    items = r.json()["items"]
    assert [p["title"] for p in items] == ["Ugradbeni ormar"]
    assert (items[0]["version"], items[0]["author"]) == (1, "ai")
    r = await ana.get(f"/api/packages/{items[0]['id']}")
    assert r.status_code == 200
    package = r.json()
    assert package["title"] == "Ugradbeni ormar"
    assert (package["version"], package["author"]) == (1, "ai")
    assert package["number"] == 1
    assert package["content"].rstrip() == CLOSET_CONTENT.rstrip()

    # And the stream contained a package event for it
    package_events = [data for event, data in events if event == "package"]
    assert {"id": package["id"], "title": "Ugradbeni ormar", "version": 1} in package_events, events


async def test_the_agent_edits_a_package_in_place(user_client, new_project, use_scenario, send_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]

    # Given the package "Ugradbeni ormar" contains "širina 180 cm (naveo klijent)"
    before = await closet_package(ana, pid, use_scenario, send_message)
    assert "širina 180 cm (naveo klijent)" in before["content"]

    # When Ana writes "Ormar je ipak širok 200 cm"
    await use_scenario("closet_width_change")
    status, events = await send_message(ana, pid, "Ormar je ipak širok 200 cm")
    assert status == 200 and events[-1][0] == "done", events

    # Then the package is version 2 by ai, with "širina 200 cm (naveo klijent)" and everything else unchanged
    r = await ana.get(f"/api/packages/{before['id']}")
    after = r.json()
    assert (after["version"], after["author"]) == (2, "ai")
    assert "širina 200 cm (naveo klijent)" in after["content"]
    assert after["content"] == before["content"].replace("širina 180 cm", "širina 200 cm")
    assert after["title"] == before["title"]


async def test_an_edit_of_text_that_is_not_there_changes_nothing(user_client, new_project, use_scenario, send_message, llm_calls):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]

    # Given the package "Ugradbeni ormar" at version 1
    before = await closet_package(ana, pid, use_scenario, send_message)
    assert before["version"] == 1

    # When the agent tries to replace text that is not in it
    await use_scenario("closet_missing_text")
    status, events = await send_message(ana, pid, "Promijeni visinu ormara na 280 cm.")
    assert status == 200 and events[-1][0] == "done", events

    # Then the package is still version 1, unchanged
    after = (await ana.get(f"/api/packages/{before['id']}")).json()
    assert after["version"] == 1
    assert (after["title"], after["content"]) == (before["title"], before["content"])
    versions = (await ana.get(f"/api/packages/{before['id']}/versions")).json()["items"]
    assert [v["version"] for v in versions] == [1]

    # And the agent was told text_not_found
    result = tool_result(await llm_calls(), "edit_package", old_text="visina 300 cm")
    assert result is not None, "no request carried the result of the edit_package call"
    assert "text_not_found" in result


async def test_one_answer_makes_one_version(user_client, new_project, use_scenario, send_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]

    # Given the package "Ugradbeni ormar" at version 1
    before = await closet_package(ana, pid, use_scenario, send_message)
    assert before["version"] == 1

    # When in one answer the agent makes two edits and renames it "Ormar u hodniku"
    await use_scenario("closet_two_edits_rename")
    status, events = await send_message(ana, pid, "Neka vrata budu krilna vrata, dubina je 65 cm, i nazovi ga Ormar u hodniku.")
    assert status == 200 and events[-1][0] == "done", events

    # Then the package is version 2 with both edits and the new title, and there is no version 3
    after = (await ana.get(f"/api/packages/{before['id']}")).json()
    assert after["version"] == 2
    assert after["title"] == "Ormar u hodniku"
    assert after["number"] == before["number"] == 1
    assert after["content"] == (
        before["content"]
        .replace("- Klizna vrata", "- Krilna vrata")
        .replace("dubina 60 cm (procjena s fotografija)", "dubina 65 cm (naveo klijent)")
    )
    assert (await ana.get(f"/api/packages/{before['id']}", params={"version": 3})).status_code == 404
    versions = (await ana.get(f"/api/packages/{before['id']}/versions")).json()["items"]
    assert [v["version"] for v in versions] == [2, 1]


async def test_client_edits_a_package(user_client, new_project, use_scenario, send_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")

    # Given the package "Ugradbeni ormar" at version 1
    v1 = await closet_package(ana, project["id"], use_scenario, send_message)
    assert v1["version"] == 1

    # When Ana saves it with an added line "- Bez ručki (push-to-open)", based on version 1
    r = await save(ana, v1, with_no_handles(v1["content"]), base_version=1)

    # Then the package is version 2 by client, with that line
    assert r.status_code == 200, r.text
    assert (r.json()["version"], r.json()["author"]) == (2, "client")
    latest = (await ana.get(f"/api/packages/{v1['id']}")).json()
    assert (latest["version"], latest["author"]) == (2, "client")
    assert NO_HANDLES in latest["content"]

    # And version 1 is still readable, without it
    r = await ana.get(f"/api/packages/{v1['id']}", params={"version": 1})
    assert r.status_code == 200
    assert r.json()["version"] == 1
    assert NO_HANDLES not in r.json()["content"]
    assert r.json()["content"] == v1["content"]


async def test_saving_an_outdated_version_is_refused(user_client, new_project, use_scenario, send_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")

    # Given the package is at version 2
    v1 = await closet_package(ana, project["id"], use_scenario, send_message)
    r = await save(ana, v1, with_no_handles(v1["content"]), base_version=1)
    assert r.status_code == 200, r.text
    v2 = (await ana.get(f"/api/packages/{v1['id']}")).json()
    assert v2["version"] == 2

    # When Ana saves changes based on version 1
    r = await save(ana, v1, v1["content"] + "- Ladice s unutarnje strane\n", base_version=1)

    # Then the answer is 409 version_conflict and the package is still version 2, unchanged
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "version_conflict"
    now = (await ana.get(f"/api/packages/{v1['id']}")).json()
    assert now["version"] == 2
    assert (now["title"], now["content"], now["author"]) == (v2["title"], v2["content"], v2["author"])


async def test_the_client_cannot_save_while_the_agent_works(user_client, new_project, use_scenario, send_message, start_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]
    before = await closet_package(ana, pid, use_scenario, send_message)

    # Given the agent is still answering a message
    await use_scenario("slow_answer")
    running = await start_message(ana, pid, "Kada bi ormar mogao biti gotov?")
    assert running.status_code == 200
    assert not running.finished

    # When Ana saves the package, or deletes it
    saved = await save(ana, before, with_no_handles(before["content"]))
    deleted = await ana.delete(f"/api/packages/{before['id']}")

    # Then both answers are 409 agent_working and the package is unchanged
    assert saved.status_code == 409
    assert saved.json()["error"]["code"] == "agent_working"
    assert deleted.status_code == 409
    assert deleted.json()["error"]["code"] == "agent_working"
    r = await ana.get(f"/api/packages/{before['id']}")
    assert r.status_code == 200
    now = r.json()
    assert (now["version"], now["title"], now["content"]) == (before["version"], before["title"], before["content"])

    status, events = await running.finish()
    assert status == 200 and events[-1][0] == "done", events


async def test_the_agent_works_on_the_clients_latest_text(user_client, new_project, use_scenario, send_message, llm_calls):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]

    # Given Ana edited the package and added "- Bez ručki (push-to-open)"
    v1 = await closet_package(ana, pid, use_scenario, send_message)
    r = await save(ana, v1, with_no_handles(v1["content"]))
    assert r.status_code == 200, r.text
    earlier = len(await llm_calls())

    # When Ana writes another message
    await use_scenario("short_reply")
    status, events = await send_message(ana, pid, "Kada bi ormar mogao biti gotov?")
    assert status == 200 and events[-1][0] == "done", events

    # Then the request to the AI contains the package with "Bez ručki (push-to-open)"
    calls = (await llm_calls())[earlier:]
    assert calls, "the AI received no request for the new message"
    assert "Bez ručki (push-to-open)" in request_text(calls[0])


async def test_client_deletes_a_package(user_client, new_project, use_scenario, send_message, llm_calls):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]

    # Given Ana's project has the packages "Ugradbeni ormar" and "Keramičarski radovi"
    await use_scenario("two_packages")
    status, events = await send_message(ana, pid, "Trebam ormar u hodniku i nove pločice u kupaonici.")
    assert status == 200 and events[-1][0] == "done", events
    items = (await ana.get(f"/api/projects/{pid}/packages")).json()["items"]
    assert [(p["number"], p["title"]) for p in items] == [(1, "Ugradbeni ormar"), (2, "Keramičarski radovi")]
    closet = next(p for p in items if p["title"] == "Ugradbeni ormar")
    closet_text = (await ana.get(f"/api/packages/{closet['id']}")).json()["content"]
    assert "širina 180 cm (naveo klijent)" in closet_text

    # When Ana deletes "Ugradbeni ormar" and then writes a message
    r = await ana.delete(f"/api/packages/{closet['id']}")
    assert r.status_code == 204
    earlier = len(await llm_calls())
    await use_scenario("short_reply")
    status, events = await send_message(ana, pid, "Kada možemo početi?")
    assert status == 200 and events[-1][0] == "done", events

    # Then the project lists only "Keramičarski radovi", and asking for the deleted one is 404
    items = (await ana.get(f"/api/projects/{pid}/packages")).json()["items"]
    assert [p["title"] for p in items] == ["Keramičarski radovi"]
    r = await ana.get(f"/api/packages/{closet['id']}")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"

    # And the request to the AI no longer contains the deleted package's text
    calls = (await llm_calls())[earlier:]
    assert calls, "the AI received no request for the new message"
    for call in calls:
        text = request_text(call)
        assert "pod 4,5 m² (naveo klijent)" in text, "the remaining package is missing from the request"
        assert "širina 180 cm (naveo klijent)" not in text


async def test_version_history_and_limits(user_client, new_project, use_scenario, send_message):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Stan Trešnjevka", city="Zagreb")
    pid = project["id"]

    # Given a package edited by ai, then client, then ai (versions 1 to 3)
    v1 = await closet_package(ana, pid, use_scenario, send_message)
    r = await save(ana, v1, with_no_handles(v1["content"]))
    assert r.status_code == 200, r.text
    await use_scenario("closet_width_change")
    status, events = await send_message(ana, pid, "Ormar je ipak širok 200 cm")
    assert status == 200 and events[-1][0] == "done", events
    v3 = (await ana.get(f"/api/packages/{v1['id']}")).json()
    assert v3["version"] == 3

    # When Ana lists its versions
    r = await ana.get(f"/api/packages/{v1['id']}/versions")

    # Then Ana gets 3, 2, 1 with authors ai, client, ai
    assert r.status_code == 200
    assert [(v["version"], v["author"]) for v in r.json()["items"]] == [(3, "ai"), (2, "client"), (1, "ai")]

    # When Ana saves content of 50,001 characters
    r = await save(ana, v3, "a" * 50001)

    # Then the answer is 422 too_long and there is no version 4
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    assert {"field": "content", "code": "too_long"} in error["details"]["fields"]
    assert (await ana.get(f"/api/packages/{v1['id']}")).json()["version"] == 3
    assert (await ana.get(f"/api/packages/{v1['id']}", params={"version": 4})).status_code == 404
    versions = (await ana.get(f"/api/packages/{v1['id']}/versions")).json()["items"]
    assert [v["version"] for v in versions] == [3, 2, 1]
