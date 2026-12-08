"""Developer checks around the login email and link requests."""

from urllib.parse import parse_qs, urlparse

ANA = "ana@example.com"


async def test_login_link_carries_next_and_is_the_only_link(client, allow, request_link, outbox):
    await allow(ANA)
    r = await client.post(
        "/api/auth/magic-link",
        json={"email": ANA, "locale": "en", "captcha_token": "XXXX.DUMMY.TOKEN.XXXX", "next": "/en/settings"},
    )
    assert r.status_code == 202

    mail = (await outbox(to=ANA))[-1]
    assert mail["language"] == "en"
    assert len(mail["links"]) == 1
    link = urlparse(mail["links"][0])
    assert link.path == "/en/auth/verify"
    assert parse_qs(link.query)["next"] == ["/en/settings"]


async def test_foreign_next_is_ignored(client, allow, outbox):
    await allow(ANA)
    await client.post(
        "/api/auth/magic-link",
        json={"email": ANA, "locale": "hr", "captcha_token": "XXXX.DUMMY.TOKEN.XXXX", "next": "//evil.example/x"},
    )
    link = urlparse((await outbox(to=ANA))[-1]["links"][0])
    assert "next" not in parse_qs(link.query)


async def test_rate_limit_reports_retry_after(client, user_client, request_link):
    await user_client(ANA)  # one request
    for _ in range(2):
        assert (await request_link(client, ANA)).status_code == 202
    r = await request_link(client, ANA)
    assert r.status_code == 429
    details = r.json()["error"]["details"]
    assert 0 < details["retry_after_seconds"] <= 15 * 60
    assert r.headers["retry-after"] == str(details["retry_after_seconds"])


async def test_unknown_locale_is_rejected(client, request_link):
    r = await request_link(client, ANA, locale="de")
    assert r.status_code == 422
    assert {"field": "locale", "code": "invalid_locale"} in r.json()["error"]["details"]["fields"]


async def test_remove_unknown_whitelist_address_is_not_found(user_client):
    admin = await user_client("admin@example.com")
    r = await admin.delete("/api/admin/whitelist/nobody@example.com")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
