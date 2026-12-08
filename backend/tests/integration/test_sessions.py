"""Sessions."""

ANA = "ana@example.com"


async def test_me_requires_login(client):
    # When someone who is not logged in asks for /api/me
    r = await client.get("/api/me")

    # Then it fails with `not_authenticated`
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "not_authenticated"


async def test_logout_ends_the_session(client, user_client):
    # Given ana@example.com is logged in
    ana = await user_client(ANA)
    old_session = ana.cookies.get("session")
    assert old_session, "the login did not set the `session` cookie"

    # When she logs out
    await ana.post("/api/auth/logout")

    # Then her next request to /api/me fails with `not_authenticated`
    r = await ana.get("/api/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "not_authenticated"

    # The session itself is ended (sessions are stored server-side), so the old
    # cookie value no longer works either.
    r = await client.get("/api/me", headers={"Cookie": f"session={old_session}"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "not_authenticated"
