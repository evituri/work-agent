"""Bot protection: captcha and rate limit on login link requests."""

ANA = "ana@example.com"


async def test_login_request_without_captcha_is_rejected(client, user_client, request_link, outbox):
    # Given ana@example.com has an account
    await user_client(ANA)
    before = len(await outbox(to=ANA))

    # When she asks for a login link without a captcha token
    r = await request_link(client, ANA, captcha=False)

    # Then it fails with `captcha_failed` and no email is sent
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "captcha_failed"
    assert len(await outbox(to=ANA)) == before


async def test_too_many_link_requests_for_one_email(client, user_client, request_link, clock):
    # Given ana@example.com has an account (created an hour earlier, so the login that
    # creates it is outside the 15-minute window below)
    clock.set("2026-11-21T09:00:00Z")
    await user_client(ANA)

    # When she asks for a login link 4 times within 15 minutes
    clock.set("2026-11-21T10:00:00Z")
    responses = [await request_link(client, ANA) for _ in range(4)]

    # Then the first 3 succeed and the 4th fails with `rate_limited`
    assert [r.status_code for r in responses[:3]] == [202, 202, 202]
    assert responses[3].status_code == 429
    assert responses[3].json()["error"]["code"] == "rate_limited"

    # And 15 minutes after the first request she can ask again
    # (time is stopped at 10:00:00 for all four requests; one second past the 15 minutes
    # avoids depending on whether the window's end is inclusive)
    clock.set("2026-11-21T10:15:01Z")
    r = await request_link(client, ANA)
    assert r.status_code == 202
