"""Small pure functions: email normalisation, `next` paths, links, roles, error field names."""

import pytest

from app.domain.auth import login_link, safe_next
from app.domain.users import clean_roles
from app.errors import validation_fields
from app.validation import is_valid_email, normalize_email


def test_emails_are_trimmed_and_lower_cased():
    assert normalize_email("  MARKO@Example.com ") == "marko@example.com"
    assert is_valid_email("ana@example.com")
    assert not is_valid_email("not-an-email")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/hr/settings", "/hr/settings"),
        ("/en/app?x=1", "/en/app?x=1"),
        ("//evil.example", None),
        ("https://evil.example", None),
        ("/\\evil.example", None),
        ("", None),
        (None, None),
    ],
)
def test_next_must_be_a_local_path(value, expected):
    assert safe_next(value) == expected


def test_login_link_carries_token_and_encoded_next():
    assert login_link("http://x", "en", "abc", "/en/settings") == "http://x/en/auth/verify?token=abc&next=%2Fen%2Fsettings"
    assert login_link("http://x", "hr", "abc", None) == "http://x/hr/auth/verify?token=abc"


def test_roles_are_sorted_and_checked():
    assert clean_roles(["contractor", "client", "client"]) == ["client", "contractor"]
    with pytest.raises(ValueError):
        clean_roles(["owner"])


def test_validation_field_names():
    errors = [
        {"loc": ("body", "emails", 2), "type": "invalid_email"},
        {"loc": ("body", "name"), "type": "string_too_long"},
    ]
    assert validation_fields(errors) == [
        {"field": "emails[2]", "code": "invalid_email"},
        {"field": "name", "code": "too_long"},
    ]
