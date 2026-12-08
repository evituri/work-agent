"""The email whitelist."""

from urllib.parse import parse_qs, urlparse

ANA = "ana@example.com"
MARKO = "marko@example.com"
IVAN = "ivan@example.com"
ADMIN = "admin@example.com"


def token_in(link: str) -> str:
    return parse_qs(urlparse(link).query)["token"][0]


async def user_emails(admin) -> list[str]:
    r = await admin.get("/api/admin/users")
    assert r.status_code == 200
    return [u["email"] for u in r.json()["items"]]


async def test_admin_fills_whitelist(user_client):
    admin = await user_client(ADMIN)

    # When the admin adds "ana@example.com", " MARKO@Example.com " and "ana@example.com" again
    await admin.post(
        "/api/admin/whitelist",
        json={"emails": ["ana@example.com", " MARKO@Example.com ", "ana@example.com"]},
    )

    # Then the whitelist contains ana@example.com and marko@example.com, once each, in lower case
    r = await admin.get("/api/admin/whitelist")
    assert r.status_code == 200
    items = r.json()["items"]
    assert [e["email"] for e in items] == [ANA, MARKO]

    # And each entry shows that it was added by admin@example.com and has no account yet
    for entry in items:
        assert entry["added_by"] == ADMIN
        assert entry["has_account"] is False


async def test_only_whitelisted_emails_create_account(client, allow, user_client, request_link, outbox):
    # Given the admin has put ana@example.com on the whitelist; ivan@example.com is not on it
    await allow(ANA)

    # When both ask for a login link
    await request_link(client, ANA)
    await request_link(client, IVAN)

    # Then ana receives a link, opens it and has a client account
    ana_mails = await outbox(to=ANA)
    assert len(ana_mails) == 1
    r = await client.post("/api/auth/verify", json={"token": token_in(ana_mails[0]["links"][0])})
    assert r.status_code == 200
    assert r.json()["email"] == ANA
    assert r.json()["roles"] == ["client"]

    # And ivan receives no email and no account exists for him
    assert await outbox(to=IVAN) == []
    admin = await user_client(ADMIN)
    emails = await user_emails(admin)
    assert ANA in emails
    assert IVAN not in emails


async def test_removed_before_first_login_cannot_create_account(client, allow, user_client, request_link, outbox):
    # Given ana@example.com is on the whitelist and has been sent a login link
    await allow(ANA)
    assert (await request_link(client, ANA)).status_code == 202
    token = token_in((await outbox(to=ANA))[-1]["links"][0])

    # When the admin removes her from the whitelist and she then opens the link
    admin = await user_client(ADMIN)
    r = await admin.delete(f"/api/admin/whitelist/{ANA}")
    assert r.status_code == 204
    r = await client.post("/api/auth/verify", json={"token": token})

    # Then it fails with `email_not_allowed` and no account exists for her
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "email_not_allowed"
    assert ANA not in await user_emails(admin)


async def test_removal_does_not_lock_out_existing_account(client, allow, user_client, request_link, outbox):
    # Given ana@example.com was whitelisted and has logged in once
    await allow(ANA)
    assert (await request_link(client, ANA)).status_code == 202
    r = await client.post("/api/auth/verify", json={"token": token_in((await outbox(to=ANA))[-1]["links"][0])})
    assert r.status_code == 200
    client.cookies.clear()  # a fresh browser: the check below must not ride on this session

    # When the admin removes her from the whitelist and she asks for a new login link
    admin = await user_client(ADMIN)
    r = await admin.delete(f"/api/admin/whitelist/{ANA}")
    assert r.status_code == 204
    before = len(await outbox(to=ANA))
    assert (await request_link(client, ANA)).status_code == 202

    # Then she receives the link and can log in
    mails = await outbox(to=ANA)
    assert len(mails) == before + 1
    r = await client.post("/api/auth/verify", json={"token": token_in(mails[-1]["links"][0])})
    assert r.status_code == 200
    me = await client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == ANA


async def test_invalid_address_adds_nothing(user_client):
    admin = await user_client(ADMIN)

    # When the admin adds "ana@example.com" and "not-an-email" in one go
    r = await admin.post("/api/admin/whitelist", json={"emails": ["ana@example.com", "not-an-email"]})

    # Then the request fails with `invalid_email` for "not-an-email"
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    fields = [(f["field"], f["code"]) for f in error["details"]["fields"]]
    assert fields == [("emails[1]", "invalid_email")]

    # And the whitelist is still empty
    r = await admin.get("/api/admin/whitelist")
    assert r.status_code == 200
    assert r.json()["items"] == []


async def test_only_admin_can_see_or_change_whitelist(allow, user_client):
    allow_response = await allow(MARKO)  # an address she could try to remove
    assert MARKO in allow_response.json()["added"]

    # Given ana@example.com is a client
    ana = await user_client(ANA, roles=["client"])

    # When she tries to read the whitelist, add an address, and remove an address
    attempts = [
        await ana.get("/api/admin/whitelist"),
        await ana.post("/api/admin/whitelist", json={"emails": [IVAN]}),
        await ana.delete(f"/api/admin/whitelist/{MARKO}"),
    ]

    # Then every attempt fails with `forbidden`
    for r in attempts:
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "forbidden"
