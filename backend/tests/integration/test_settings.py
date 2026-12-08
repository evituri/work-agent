"""Language and user settings."""

from urllib.parse import urlparse

ANA = "ana@example.com"


async def test_saved_language_is_used_for_emails(client, user_client, request_link, outbox):
    # Given ana@example.com is logged in with language `hr`
    ana = await user_client(ANA, locale="hr")

    # When she changes her language to `en` ...
    r = await ana.patch("/api/me", json={"locale": "en"})
    assert r.status_code == 200
    # ... and later asks for a new login link (from the login form, which is Croatian by
    # default: the saved language, not the page's, decides the email's language)
    before = len(await outbox(to=ANA))
    r = await request_link(client, ANA, locale="hr")
    assert r.status_code == 202

    # Then the email is in English and its link starts with /en/
    mails = await outbox(to=ANA)
    assert len(mails) == before + 1
    mail = mails[-1]
    assert mail["language"] == "en"
    assert urlparse(mail["links"][0]).path.startswith("/en/")


async def test_name_over_100_characters_is_rejected(user_client):
    ana = await user_client(ANA)

    # When a logged-in user saves a 101-character name
    r = await ana.patch("/api/me", json={"name": "a" * 101})

    # Then it fails with `validation_error`, field `name`, code `too_long`
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    fields = [(f["field"], f["code"]) for f in error["details"]["fields"]]
    assert ("name", "too_long") in fields
