"""The answer's working copy and the agent's tools: rules checked by code."""

import json
from datetime import UTC, datetime

import pytest

from app.agents.tools import run_tool, tool_specs
from app.agents.workspace import ToolError, WorkPackage, Workspace
from app.llm.types import ToolCall

NOW = datetime(2026, 11, 23, 10, 0, tzinfo=UTC)
CLOSET = "## Opseg radova\n- Klizna vrata\n\n## Količine\n- širina 180 cm (naveo klijent)\n"


def workspace(**overrides) -> Workspace:
    values = dict(locale="hr", title="Stan", city="Zagreb", facts=[], open_questions=[],
                  packages={1: WorkPackage(number=1, title="Ugradbeni ormar", content=CLOSET, id=None, version=1)},
                  next_number=2)
    values.update(overrides)
    return Workspace(**values)


def call(name: str, **args) -> ToolCall:
    return ToolCall(id="toolu_1", name=name, input=args)


def result(ws: Workspace, name: str, **args) -> tuple[dict, bool]:
    r = run_tool(ws, call(name, **args), NOW)
    return json.loads(r.content), r.is_error


def test_the_agent_is_offered_the_six_tools():
    assert [t.name for t in tool_specs()] == [
        "set_fact", "remove_fact", "set_open_questions", "create_package", "edit_package", "rename_package",
    ]
    assert all(t.input_schema["type"] == "object" for t in tool_specs())


@pytest.mark.parametrize("kept", ["stated_by_client", "measured"])
def test_a_photo_estimate_never_replaces_a_client_value(kept):
    ws = workspace()
    ws.set_fact("floor_area", "Površina poda", "4,5 m²", kept, NOW)
    body, is_error = result(ws, "set_fact", key="floor_area", label="Površina poda", value="5 m²",
                            source="estimated_from_photos")
    assert is_error and body["error"] == "client_value_kept"
    assert (ws.facts[0]["value"], ws.facts[0]["source"]) == ("4,5 m²", kept)


def test_an_estimate_may_replace_an_estimate_and_the_client_may_replace_an_estimate():
    ws = workspace()
    ws.set_fact("wall_area", "Zidovi", "18 m²", "estimated_from_photos", NOW)
    ws.set_fact("wall_area", "Zidovi", "19 m²", "estimated_from_photos", NOW)
    ws.set_fact("wall_area", "Zidovi", "20 m²", "stated_by_client", NOW)
    assert [(f["value"], f["source"]) for f in ws.facts] == [("20 m²", "stated_by_client")]


def test_facts_keep_the_agents_order_and_an_unchanged_fact_is_no_change():
    ws = workspace(facts=[{"key": "a", "label": "A", "value": "1", "source": "measured", "updated_at": NOW.isoformat()}])
    ws.set_fact("b", "B", "2", "measured", NOW)
    ws.set_fact("a", "A", "1", "measured", datetime(2027, 1, 1, tzinfo=UTC))
    assert [f["key"] for f in ws.facts] == ["a", "b"]
    assert ws.facts[0]["updated_at"] == NOW.isoformat()


def test_removing_an_unknown_fact_is_not_found():
    body, is_error = result(workspace(), "remove_fact", key="nothing")
    assert is_error and body["error"] == "not_found"


def test_invalid_input_is_not_applied():
    ws = workspace()
    body, is_error = result(ws, "set_fact", key="Bad Key", label="x", value="y", source="guessed")
    assert is_error and body["error"] == "invalid_input"
    assert {d["field"] for d in body["details"]} == {"key", "source"}
    assert ws.facts == []


def test_an_unknown_tool_is_an_error():
    body, is_error = result(workspace(), "delete_everything")
    assert is_error and body["error"] == "unknown_tool"


def test_new_packages_get_the_next_numbers():
    ws = workspace(next_number=5)
    first, _ = result(ws, "create_package", title="Keramičarski radovi", content="## Opseg radova\n")
    second, _ = result(ws, "create_package", title="Soboslikarski radovi", content="## Opseg radova\n")
    assert (first["number"], second["number"]) == (5, 6)
    assert [p.number for p in ws.changed_packages()] == [5, 6]


def test_titles_and_documents_have_limits():
    ws = workspace()
    body, _ = result(ws, "create_package", title="x" * 101, content="")
    assert body["error"] == "too_long"
    body, _ = result(ws, "create_package", title="Ormar", content="x" * 50_001)
    assert body["error"] == "too_long"
    body, _ = result(ws, "rename_package", package=1, title="y" * 101)
    assert body["error"] == "too_long"
    body, _ = result(ws, "edit_package", package=1, old_text="- Klizna vrata", new_text="x" * 50_001)
    assert body["error"] == "too_long"
    assert ws.packages[1].content == CLOSET and not ws.packages[1].changed


def test_an_edit_replaces_exactly_one_piece_of_text():
    ws = workspace()
    body, is_error = result(ws, "edit_package", package=1, old_text="širina 180 cm", new_text="širina 200 cm")
    assert not is_error and body == {"ok": True}
    assert ws.packages[1].content == CLOSET.replace("širina 180 cm", "širina 200 cm")
    assert ws.packages[1].changed


@pytest.mark.parametrize(
    ("old_text", "code"),
    [("visina 300 cm", "text_not_found"), ("cm", "text_not_unique")],
)
def test_an_edit_that_does_not_fit_changes_nothing(old_text, code):
    ws = workspace(packages={1: WorkPackage(number=1, title="Ormar", content=CLOSET + "- dubina 60 cm\n", id=None, version=1)})
    before = ws.packages[1].content
    body, is_error = result(ws, "edit_package", package=1, old_text=old_text, new_text="x")
    assert is_error and body["error"] == code
    assert ws.packages[1].content == before


def test_an_unknown_package_number_is_not_found():
    body, _ = result(workspace(), "edit_package", package=7, old_text="a", new_text="b")
    assert body["error"] == "not_found"
    body, _ = result(workspace(), "rename_package", package=7, title="Novo")
    assert body["error"] == "not_found"


def test_tool_errors_carry_a_code():
    with pytest.raises(ToolError) as caught:
        workspace().package(3)
    assert caught.value.code == "not_found"
