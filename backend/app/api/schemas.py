"""API request and response schemas."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator
from pydantic_core import PydanticCustomError

from app.domain import limits
from app.validation import Email, Locale, LocaleCode, OptionalText, RequiredText

Role = Literal["admin", "client", "contractor"]

# ISO 8601 in UTC with a `Z`.
UtcDatetime = Annotated[
    datetime,
    PlainSerializer(lambda d: d.astimezone(UTC).isoformat().replace("+00:00", "Z"), return_type=str),
]


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any]


class ErrorResponse(BaseModel):
    """Every error has this shape."""

    error: ErrorDetail


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str | None
    roles: list[Role]
    locale: LocaleCode
    created_at: UtcDatetime


class UserList(BaseModel):
    items: list[UserOut]


class MagicLinkIn(BaseModel):
    email: Email
    locale: Locale = "hr"
    captcha_token: str | None = None
    next: str | None = None


class Accepted(BaseModel):
    status: Literal["accepted"] = "accepted"


class VerifyIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class MeUpdate(BaseModel):
    name: Annotated[str, Field(max_length=100)] | None = None
    locale: Locale | None = None


class Health(BaseModel):
    status: Literal["ok", "error"]
    db: Literal["ok", "error"]
    llm_provider: str


class WhitelistEntryOut(BaseModel):
    email: str
    added_at: UtcDatetime
    added_by: str | None
    has_account: bool


class WhitelistList(BaseModel):
    items: list[WhitelistEntryOut]


class WhitelistAdd(BaseModel):
    emails: list[Email]


class WhitelistAddResult(BaseModel):
    added: list[str]
    already_listed: list[str]


# --------------------------------------------------------------------------- projects

FactSource = Literal["measured", "estimated_from_photos", "stated_by_client"]


class ProjectIn(BaseModel):
    title: RequiredText(limits.PROJECT_TITLE_MAX)  # type: ignore[valid-type]
    city: OptionalText(limits.PROJECT_CITY_MAX) = None  # type: ignore[valid-type]


class ProjectOut(BaseModel):
    id: uuid.UUID
    title: str
    city: str | None
    locale: LocaleCode
    created_at: UtcDatetime
    updated_at: UtcDatetime
    photo_count: int
    package_titles: list[str]
    open_question_count: int


class ProjectList(BaseModel):
    items: list[ProjectOut]


class FactOut(BaseModel):
    key: str
    label: str
    value: str
    source: FactSource
    updated_at: UtcDatetime


class PanelOut(BaseModel):
    facts: list[FactOut]
    open_questions: list[str]


class PhotoOut(BaseModel):
    id: uuid.UUID
    content_type: str
    width: int
    height: int
    created_at: UtcDatetime


class MessageIn(BaseModel):
    text: RequiredText(limits.MESSAGE_TEXT_MAX, strip=False)  # type: ignore[valid-type]
    photo_ids: list[str] = Field(default_factory=list)

    @field_validator("photo_ids")
    @classmethod
    def _at_most_ten(cls, value: list[str]) -> list[str]:
        if len(value) > limits.PHOTOS_PER_MESSAGE:
            raise PydanticCustomError("too_many_photos", "At most {max} photos per message",
                                      {"max": limits.PHOTOS_PER_MESSAGE})
        return value


class MessageOut(BaseModel):
    id: uuid.UUID
    role: Literal["user", "assistant"]
    text: str
    photo_ids: list[uuid.UUID]
    created_at: UtcDatetime


class MessageList(BaseModel):
    items: list[MessageOut]
    agent_working: bool


# --------------------------------------------------------------------------- packages

Author = Literal["ai", "client"]


class PackageSummary(BaseModel):
    """A package without its content (lists)."""

    id: uuid.UUID
    project_id: uuid.UUID
    number: int
    title: str
    version: int
    author: Author
    created_at: UtcDatetime


class PackageOut(PackageSummary):
    content: str


class PackageList(BaseModel):
    items: list[PackageSummary]


class PackageIn(BaseModel):
    base_version: int = Field(ge=1)
    title: RequiredText(limits.PACKAGE_TITLE_MAX)  # type: ignore[valid-type]
    content: Annotated[str, Field(max_length=limits.PACKAGE_CONTENT_MAX)]


class VersionOut(BaseModel):
    version: int
    author: Author
    created_at: UtcDatetime


class VersionList(BaseModel):
    items: list[VersionOut]


# --------------------------------------------------------------------------- chat event stream (documentation)


class DeltaEvent(BaseModel):
    text: str


class PackageEvent(BaseModel):
    id: uuid.UUID
    title: str
    version: int


class DoneEvent(BaseModel):
    message_id: uuid.UUID


class ErrorEvent(BaseModel):
    code: Literal["ai_failed", "ai_loop_limit"]
