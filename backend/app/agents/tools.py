"""The tools the intake agent is offered, their input schemas and how they change the workspace.

Every input is validated; an invalid one is not applied and the model gets an error result.
"""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.agents.workspace import ToolError, Workspace
from app.domain import limits
from app.llm.types import ToolCall, ToolResult, ToolSpec

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SetFact(_Input):
    """Add or update a key fact shown in the project panel."""

    key: Annotated[str, Field(pattern=r"^[a-z0-9_]{1,64}$", description="Stable id: lower case letters, digits, _")]
    label: Annotated[ShortText, Field(description="Short label in the project's language")]
    value: Annotated[ShortText, Field(description="Short value with its unit, e.g. '250 cm'")]
    source: Annotated[Literal["measured", "estimated_from_photos", "stated_by_client"],
                      Field(description="Where the value comes from")]


class RemoveFact(_Input):
    """Remove a key fact that no longer applies."""

    key: str


class SetOpenQuestions(_Input):
    """Replace the list of open questions shown to the client (the most important first)."""

    questions: Annotated[list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]],
                         Field(max_length=30)]


class CreatePackage(_Input):
    """Create a work package document. Returns its number, used to refer to it from now on."""

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    content: Annotated[str, Field(description="The whole document in markdown")]


class EditPackage(_Input):
    """Replace one exact, unique piece of a package's current text with new text."""

    package: Annotated[int, Field(description="The package number")]
    old_text: Annotated[str, Field(min_length=1, description="Exact text from the package's current text")]
    new_text: str


class RenamePackage(_Input):
    """Give a package a new title."""

    package: Annotated[int, Field(description="The package number")]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _check_title(title: str) -> None:
    if len(title) > limits.PACKAGE_TITLE_MAX:
        raise ToolError("too_long", f"A title may have at most {limits.PACKAGE_TITLE_MAX} characters.")


def _set_fact(ws: Workspace, data: SetFact, now: datetime) -> dict[str, Any]:
    ws.set_fact(data.key, data.label, data.value, data.source, now)
    return {"ok": True}


def _remove_fact(ws: Workspace, data: RemoveFact, now: datetime) -> dict[str, Any]:
    ws.remove_fact(data.key)
    return {"ok": True}


def _set_open_questions(ws: Workspace, data: SetOpenQuestions, now: datetime) -> dict[str, Any]:
    ws.set_open_questions(data.questions)
    return {"ok": True}


def _create_package(ws: Workspace, data: CreatePackage, now: datetime) -> dict[str, Any]:
    _check_title(data.title)
    if len(data.content) > limits.PACKAGE_CONTENT_MAX:
        raise ToolError("too_long", f"A document may have at most {limits.PACKAGE_CONTENT_MAX} characters.")
    package = ws.create_package(data.title, data.content)
    return {"ok": True, "number": package.number}


def _edit_package(ws: Workspace, data: EditPackage, now: datetime) -> dict[str, Any]:
    ws.edit_package(data.package, data.old_text, data.new_text, limits.PACKAGE_CONTENT_MAX)
    return {"ok": True}


def _rename_package(ws: Workspace, data: RenamePackage, now: datetime) -> dict[str, Any]:
    _check_title(data.title)
    ws.rename_package(data.package, data.title)
    return {"ok": True}


_TOOLS: dict[str, tuple[type[_Input], Callable[[Workspace, Any, datetime], dict[str, Any]]]] = {
    "set_fact": (SetFact, _set_fact),
    "remove_fact": (RemoveFact, _remove_fact),
    "set_open_questions": (SetOpenQuestions, _set_open_questions),
    "create_package": (CreatePackage, _create_package),
    "edit_package": (EditPackage, _edit_package),
    "rename_package": (RenamePackage, _rename_package),
}


def _schema(model: type[_Input]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema.pop("title", None)
    schema.pop("description", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
    return schema


def tool_specs() -> list[ToolSpec]:
    return [
        ToolSpec(name=name, description=(model.__doc__ or "").strip(), input_schema=_schema(model))
        for name, (model, _) in _TOOLS.items()
    ]


def run_tool(ws: Workspace, call: ToolCall, now: datetime) -> ToolResult:
    """Applies one tool call to the workspace and returns the result for the model."""
    entry = _TOOLS.get(call.name)
    if entry is None:
        return _error(call, "unknown_tool", f"There is no tool named {call.name!r}.")
    model, handler = entry
    try:
        data = model.model_validate(call.input)
    except ValidationError as exc:
        problems = [{"field": ".".join(str(p) for p in e["loc"]), "problem": e["msg"]} for e in exc.errors()]
        return _error(call, "invalid_input", "The input is not valid; nothing changed.", problems)
    try:
        result = handler(ws, data, now)
    except ToolError as exc:
        return _error(call, exc.code, exc.message)
    return ToolResult(tool_call_id=call.id, content=json.dumps(result, ensure_ascii=False))


def _error(call: ToolCall, code: str, message: str, details: Any = None) -> ToolResult:
    body: dict[str, Any] = {"error": code, "message": message}
    if details:
        body["details"] = details
    return ToolResult(tool_call_id=call.id, content=json.dumps(body, ensure_ascii=False), is_error=True)
