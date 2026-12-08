"""Roles and the health check."""

ANA = "ana@example.com"
ADMIN = "admin@example.com"


async def test_only_admin_sees_user_list(user_client):
    # Given users ana@example.com (client) and admin@example.com (admin)
    ana = await user_client(ANA, roles=["client"])
    admin = await user_client(ADMIN)

    # When each of them asks for the user list
    ana_response = await ana.get("/api/admin/users")
    admin_response = await admin.get("/api/admin/users")

    # Then ana gets `forbidden`
    assert ana_response.status_code == 403
    assert ana_response.json()["error"]["code"] == "forbidden"

    # And the admin gets both users, ordered by email
    assert admin_response.status_code == 200
    assert [u["email"] for u in admin_response.json()["items"]] == [ADMIN, ANA]


async def test_health_check(client):
    # When the health check is called
    r = await client.get("/api/health")

    # Then `status` and `db` are both `ok`
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
