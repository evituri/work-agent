"""The working copy an answer changes: facts, open questions and packages. Tools change only this
copy; it is saved as a whole when the answer ends successfully, so a failed answer changes nothing."""

import copy
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

FACT_SOURCES = ("measured", "estimated_from_photos", "stated_by_client")
# Sources an estimate from photos may never replace.
CLIENT_SOURCES = ("measured", "stated_by_client")


@dataclass
class WorkPackage:
    number: int
    title: str
    content: str
    id: uuid.UUID | None = None  # the database id, once saved
    version: int = 0  # the latest saved version (0: not saved yet)
    created: bool = False  # created in this answer
    changed: bool = False


@dataclass
class Workspace:
    locale: str
    title: str
    city: str | None
    facts: list[dict[str, Any]]
    open_questions: list[str]
    packages: dict[int, WorkPackage]
    next_number: int
    original_facts: list[dict[str, Any]] = field(default_factory=list)
    original_questions: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.original_facts = copy.deepcopy(self.facts)
        self.original_questions = list(self.open_questions)

    # ------------------------------------------------------------------ reading

    def current_packages(self) -> list[WorkPackage]:
        return [self.packages[n] for n in sorted(self.packages)]

    def panel_changed(self) -> bool:
        return self.facts != self.original_facts or self.open_questions != self.original_questions

    def changed_packages(self) -> list[WorkPackage]:
        return [p for p in self.current_packages() if p.created or p.changed]

    # ------------------------------------------------------------------ changes

    def set_fact(self, key: str, label: str, value: str, source: str, now: datetime) -> None:
        new = {"key": key, "label": label, "value": value, "source": source,
               "updated_at": now.astimezone(UTC).isoformat()}
        for index, fact in enumerate(self.facts):
            if fact["key"] == key:
                if source == "estimated_from_photos" and fact["source"] in CLIENT_SOURCES:
                    raise ToolError("client_value_kept",
                                    f"Not applied: '{key}' is {fact['value']!r}, {fact['source']}; "
                                    "an estimate from photos never replaces the client's value.")
                if (fact["label"], fact["value"], fact["source"]) != (label, value, source):
                    self.facts[index] = new
                return
        self.facts.append(new)

    def remove_fact(self, key: str) -> None:
        for index, fact in enumerate(self.facts):
            if fact["key"] == key:
                del self.facts[index]
                return
        raise ToolError("not_found", f"There is no fact with the key '{key}'.")

    def set_open_questions(self, questions: list[str]) -> None:
        self.open_questions = list(questions)

    def create_package(self, title: str, content: str) -> WorkPackage:
        package = WorkPackage(number=self.next_number, title=title, content=content, created=True)
        self.packages[package.number] = package
        self.next_number += 1
        return package

    def package(self, number: int) -> WorkPackage:
        if number not in self.packages:
            raise ToolError("not_found", f"There is no package number {number}.")
        return self.packages[number]

    def edit_package(self, number: int, old_text: str, new_text: str, max_length: int) -> WorkPackage:
        package = self.package(number)
        count = package.content.count(old_text)
        if count == 0:
            raise ToolError("text_not_found", f"The text was not found in package {number}; nothing changed. "
                                              "Copy the exact text from the package's current text.")
        if count > 1:
            raise ToolError("text_not_unique", f"The text appears {count} times in package {number}; nothing "
                                               "changed. Include more of the surrounding text.")
        content = package.content.replace(old_text, new_text, 1)
        if len(content) > max_length:
            raise ToolError("too_long", f"The package would have more than {max_length} characters; nothing changed.")
        if content != package.content:
            package.content = content
            package.changed = True
        return package

    def rename_package(self, number: int, title: str) -> WorkPackage:
        package = self.package(number)
        if title != package.title:
            package.title = title
            package.changed = True
        return package


class ToolError(Exception):
    """A tool input that is valid but cannot be applied. The model gets the code and message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
