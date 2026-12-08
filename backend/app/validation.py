"""Field types shared by the API schemas, raising our field error codes."""

from typing import Annotated, Any, Literal

import email_validator
from pydantic import BeforeValidator
from pydantic_core import PydanticCustomError

LOCALES = ("hr", "en")
DEFAULT_LOCALE = "hr"
LocaleCode = Literal["hr", "en"]


def normalize_email(value: str) -> str:
    """Trimmed and lower-cased."""
    return value.strip().lower()


def _check_email(value: object) -> str:
    if not isinstance(value, str):
        raise PydanticCustomError("invalid_email", "Not a valid email address")
    email = normalize_email(value)
    try:
        email_validator.validate_email(email, check_deliverability=False)
    except email_validator.EmailNotValidError as exc:
        raise PydanticCustomError("invalid_email", "Not a valid email address: {reason}", {"reason": str(exc)}) from exc
    return email


def is_valid_email(value: str) -> bool:
    try:
        _check_email(value)
    except PydanticCustomError:
        return False
    return True


def _check_locale(value: object) -> str:
    if value not in LOCALES:
        raise PydanticCustomError("invalid_locale", "Unknown locale")
    return value  # type: ignore[return-value]


Email = Annotated[str, BeforeValidator(_check_email)]
Locale = Annotated[LocaleCode, BeforeValidator(_check_locale)]


def _required(value: object, max_length: int, strip: bool) -> str:
    if value is None:
        raise PydanticCustomError("required", "This field is required")
    if not isinstance(value, str):
        raise PydanticCustomError("invalid_type", "Must be text")
    text = value.strip() if strip else value
    if not text.strip():
        raise PydanticCustomError("required", "This field is required")
    if len(text) > max_length:
        raise PydanticCustomError("too_long", "At most {max_length} characters", {"max_length": max_length})
    return text


def RequiredText(max_length: int, *, strip: bool = True) -> Any:  # noqa: N802 - used like a type
    """Text that must not be blank (`required`) and has at most `max_length` characters (`too_long`)."""
    return Annotated[str, BeforeValidator(lambda v: _required(v, max_length, strip))]


def _optional(value: object, max_length: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise PydanticCustomError("invalid_type", "Must be text")
    text = value.strip()
    if len(text) > max_length:
        raise PydanticCustomError("too_long", "At most {max_length} characters", {"max_length": max_length})
    return text or None


def OptionalText(max_length: int) -> Any:  # noqa: N802 - used like a type
    """Optional text: blank becomes None; longer than `max_length` is `too_long`."""
    return Annotated[str | None, BeforeValidator(lambda v: _optional(v, max_length))]
