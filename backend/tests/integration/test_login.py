"""Login with an email link."""

import secrets
from urllib.parse import parse_qs, urlparse

ANA = "ana@example.com"
MARKO = "marko@example.com"
IVAN = "ivan@example.com"


def token_in(link: str) -> str:
    return parse_qs(urlparse(link).query)["token"][0]


async def test_new_whitelisted_email_gets_client_account(client, allow, request_link, outbox):
    # Given ana@example.com is on the whitelist and has no account
    await allow(ANA)

    # When she asks for a login link from a Croatian page and opens the link
    r = await request_link(client, ANA, locale="hr")
    assert r.status_code == 202
    mail = (await outbox(to=ANA))[-1]
    r = await client.post("/api/auth/verify", json={"token": token_in(mail["links"][0])})

    # Then the email is in Croatian and contains one link
    assert mail["language"] == "hr"
    assert len(mail["links"]) == 1

    # And she is logged in, with roles `client` and language `hr`
    assert r.status_code == 200
    me = await client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == ANA
    assert me.json()["roles"] == ["client"]
    assert me.json()["locale"] == "hr"


async def test_login_does_not_change_existing_roles(client, user_client, request_link, outbox):
    # Given marko@example.com exists with roles `contractor`
    await user_client(MARKO, roles=["contractor"])

    # When he logs in with a login link
    r = await request_link(client, MARKO)
    assert r.status_code == 202
    mail = (await outbox(to=MARKO))[-1]
    r = await client.post("/api/auth/verify", json={"token": token_in(mail["links"][0])})
    assert r.status_code == 200

    # Then his roles are still only `contractor`
    assert r.json()["roles"] == ["contractor"]
    me = await client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["roles"] == ["contractor"]


async def test_login_link_works_only_once(client, allow, request_link, outbox):
    # Given a login link was sent to ana@example.com
    await allow(ANA)
    r = await request_link(client, ANA)
    assert r.status_code == 202
    token = token_in((await outbox(to=ANA))[-1]["links"][0])
    first = await client.post("/api/auth/verify", json={"token": token})
    assert first.status_code == 200

    # When the link is opened a second time
    second = await client.post("/api/auth/verify", json={"token": token})

    # Then the second attempt fails with `token_used`
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "token_used"


async def test_login_link_expires_after_15_minutes(client, allow, request_link, outbox, clock):
    # Given two login links were sent to ana@example.com at 10:00
    await allow(ANA)
    clock.set("2026-11-21T10:00:00Z")
    assert (await request_link(client, ANA)).status_code == 202
    assert (await request_link(client, ANA)).status_code == 202
    mails = await outbox(to=ANA)
    assert len(mails) == 2
    first_token = token_in(mails[0]["links"][0])
    second_token = token_in(mails[1]["links"][0])

    # When the first is opened at 10:14 ...
    clock.set("2026-11-21T10:14:00Z")
    first = await client.post("/api/auth/verify", json={"token": first_token})

    # Then the first logs her in
    assert first.status_code == 200
    me = await client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == ANA

    # ... and the second at 10:16: the second fails with `token_expired`
    clock.set("2026-11-21T10:16:00Z")
    second = await client.post("/api/auth/verify", json={"token": second_token})
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "token_expired"


async def test_unknown_link_is_rejected(client):
    # When a made-up token is used
    r = await client.post("/api/auth/verify", json={"token": secrets.token_urlsafe(32)})

    # Then it fails with `token_invalid`
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "token_invalid"


async def test_older_link_still_works_after_new_one(client, allow, request_link, outbox):
    # Given ana@example.com asked for a login link twice
    await allow(ANA)
    assert (await request_link(client, ANA)).status_code == 202
    assert (await request_link(client, ANA)).status_code == 202
    mails = await outbox(to=ANA)
    assert len(mails) == 2

    # When she opens the first link
    r = await client.post("/api/auth/verify", json={"token": token_in(mails[0]["links"][0])})

    # Then she is logged in
    assert r.status_code == 200
    me = await client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == ANA


async def test_invalid_email_is_rejected(client, request_link, outbox):
    # When someone asks for a login link for "not-an-email"
    r = await request_link(client, "not-an-email")

    # Then the request fails with `validation_error`, field `email`, code `invalid_email`
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    fields = [(f["field"], f["code"]) for f in error["details"]["fields"]]
    assert ("email", "invalid_email") in fields

    # And no email is sent
    assert await outbox() == []


async def test_login_form_does_not_reveal_access(client, allow, user_client, request_link, outbox):
    # Given marko@example.com has an account, ana@example.com is on the whitelist,
    # ivan@example.com is neither
    await user_client(MARKO)
    await allow(ANA)
    marko_before = len(await outbox(to=MARKO))
    ana_before = len(await outbox(to=ANA))

    # When a login link is asked for each of them
    responses = [await request_link(client, email) for email in (MARKO, ANA, IVAN)]

    # Then all three requests get the same answer (`202`)
    assert [r.status_code for r in responses] == [202, 202, 202]
    assert responses[0].content == responses[1].content == responses[2].content

    # And marko and ana receive a login email; ivan receives nothing
    assert len(await outbox(to=MARKO)) == marko_before + 1
    assert len(await outbox(to=ANA)) == ana_before + 1
    assert await outbox(to=IVAN) == []
