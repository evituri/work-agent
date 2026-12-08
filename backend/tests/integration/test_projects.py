"""Projects: creating them, and who can see and change them."""

ANA = "ana@example.com"
MARKO = "marko@example.com"
ADMIN = "admin@example.com"


def error_code(response) -> str:
    return response.json()["error"]["code"]


async def test_client_creates_a_project(user_client, new_project):
    # Given Ana is a client with language hr
    ana = await user_client(ANA, roles=["client"], locale="hr")

    # When Ana creates the project "Kupaonica Trešnjevka" in Zagreb
    project = await new_project(ana, title="Kupaonica Trešnjevka", city="Zagreb")

    # Then the project is in Ana's project list, with locale hr
    r = await ana.get("/api/projects")
    assert r.status_code == 200
    listed = [p for p in r.json()["items"] if p["id"] == project["id"]]
    assert len(listed) == 1
    assert listed[0]["title"] == "Kupaonica Trešnjevka"
    assert listed[0]["city"] == "Zagreb"
    assert listed[0]["locale"] == "hr"

    # And it has no messages, no facts, no open questions and no packages
    r = await ana.get(f"/api/projects/{project['id']}/messages")
    assert r.status_code == 200
    assert r.json()["items"] == []

    r = await ana.get(f"/api/projects/{project['id']}/panel")
    assert r.status_code == 200
    assert r.json()["facts"] == []
    assert r.json()["open_questions"] == []

    r = await ana.get(f"/api/projects/{project['id']}/packages")
    assert r.status_code == 200
    assert r.json()["items"] == []


async def test_nobody_else_sees_a_clients_project(user_client, new_project, upload_photo, send_message, use_scenario):
    # Given Ana has a project with a photo, a message, a fact and a package
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica Trešnjevka", city="Zagreb")
    pid = project["id"]
    r = await upload_photo(ana, pid, "bathroom.jpg")
    assert r.status_code == 201
    photo_id = r.json()["id"]
    await use_scenario("fact_and_package")
    status, events = await send_message(ana, pid, "Kupaonica je dugačka 250 cm, evo fotografije.", photo_ids=[photo_id])
    assert status == 200 and events[-1][0] == "done", events
    r = await ana.get(f"/api/projects/{pid}/panel")
    assert [f["key"] for f in r.json()["facts"]] == ["bathroom_length"]
    r = await ana.get(f"/api/projects/{pid}/packages")
    assert len(r.json()["items"]) == 1
    package = r.json()["items"][0]
    package_id = package["id"]

    reads = [
        f"/api/projects/{pid}",
        f"/api/projects/{pid}/messages",
        f"/api/photos/{photo_id}",
        f"/api/projects/{pid}/panel",
        f"/api/projects/{pid}/packages",
        f"/api/packages/{package_id}",
        f"/api/packages/{package_id}/versions",
        f"/api/packages/{package_id}/pdf",
    ]

    # When Marko asks for the project, its messages, photo, panel, package, versions and PDF
    marko = await user_client(MARKO, roles=["client"])

    # Then every answer is 404 not_found, and the project is not in Marko's list
    for path in reads:
        r = await marko.get(path)
        assert r.status_code == 404, f"{path}: {r.status_code}"
        assert error_code(r) == "not_found", path
    r = await marko.get("/api/projects")
    assert r.status_code == 200
    assert pid not in [p["id"] for p in r.json()["items"]]

    # And the admin can read all of them, but saving the package as admin is 403 forbidden
    admin = await user_client(ADMIN)
    for path in reads:
        r = await admin.get(path)
        assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:300]}"

    current = (await admin.get(f"/api/packages/{package_id}")).json()
    r = await admin.put(
        f"/api/packages/{package_id}",
        json={"base_version": current["version"], "title": current["title"], "content": current["content"] + "\n- Admin\n"},
    )
    assert r.status_code == 403
    assert error_code(r) == "forbidden"


async def test_only_clients_create_projects(user_client):
    # Given a user whose only role is contractor
    ivan = await user_client("ivan@example.com", roles=["contractor"])

    # When they try to create a project
    r = await ivan.post("/api/projects", json={"title": "Kupaonica", "city": "Zagreb"})

    # Then the answer is 403 forbidden
    assert r.status_code == 403
    assert error_code(r) == "forbidden"
