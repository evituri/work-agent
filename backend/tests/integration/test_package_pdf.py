"""Package documents as PDF files."""

import re
from email.message import Message

ANA = "ana@example.com"
PROJECT_TITLE = "Stan Trešnjevka"


def file_name(response) -> str | None:
    """The file name in the Content-Disposition header (plain or RFC 2231 `filename*`)."""
    header = Message()
    header["content-disposition"] = response.headers.get("content-disposition", "")
    return header.get_filename()


def shows_version(text: str, number: int) -> bool:
    """The PDF names the version: "Verzija 2", "verzija: 2", "Version 2", "v2", "v. 2"."""
    return re.search(rf"(?i)\b(verzija|version|v)\s*\.?\s*:?\s*{number}\b", text) is not None


async def closet_package(ana, project_id, use_scenario, send_message) -> dict:
    """The agent writes the package "Ugradbeni ormar" (version 1, width 180 cm)."""
    await use_scenario("closet_package")
    status, events = await send_message(ana, project_id, "Treba mi i ugradbeni ormar u hodniku")
    assert status == 200 and events[-1][0] == "done", events
    items = (await ana.get(f"/api/projects/{project_id}/packages")).json()["items"]
    closet = [p for p in items if p["title"] == "Ugradbeni ormar"]
    assert len(closet) == 1, items
    return (await ana.get(f"/api/packages/{closet[0]['id']}")).json()


async def test_a_package_downloads_as_a_pdf(user_client, new_project, use_scenario, send_message, pdf_text):
    ana = await user_client(ANA)
    project = await new_project(ana, title=PROJECT_TITLE, city="Zagreb")
    pid = project["id"]

    # Given the package "Ugradbeni ormar" at version 2 (width 200 cm), version 1 had 180 cm
    v1 = await closet_package(ana, pid, use_scenario, send_message)
    assert "širina 180 cm" in v1["content"]
    await use_scenario("closet_width_change")
    status, events = await send_message(ana, pid, "Ormar je ipak širok 200 cm")
    assert status == 200 and events[-1][0] == "done", events
    v2 = (await ana.get(f"/api/packages/{v1['id']}")).json()
    assert v2["version"] == 2 and "širina 200 cm" in v2["content"]

    # When Ana downloads its PDF
    r = await ana.get(f"/api/packages/{v1['id']}/pdf")

    # Then it is a PDF named ugradbeni-ormar-v2.pdf, whose text contains the project title, the
    # package title, the version number and "200 cm"
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content.startswith(b"%PDF")
    assert file_name(r) == "ugradbeni-ormar-v2.pdf"
    text = pdf_text(r.content)
    assert PROJECT_TITLE in text
    assert "Ugradbeni ormar" in text
    assert shows_version(text, 2), text
    assert "200 cm" in text

    # When Ana downloads version 1
    r = await ana.get(f"/api/packages/{v1['id']}/pdf", params={"version": 1})

    # Then its text contains "180 cm"
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF")
    assert "180 cm" in pdf_text(r.content)


async def test_html_in_a_document_stays_text(user_client, new_project, use_scenario, send_message, pdf_text):
    ana = await user_client(ANA)
    project = await new_project(ana, title=PROJECT_TITLE, city="Zagreb")

    # Given Ana saved a package containing "<b>važno</b>"
    v1 = await closet_package(ana, project["id"], use_scenario, send_message)
    content = v1["content"].rstrip("\n") + "\n- Napomena: <b>važno</b>\n"
    r = await ana.put(
        f"/api/packages/{v1['id']}",
        json={"base_version": v1["version"], "title": v1["title"], "content": content},
    )
    assert r.status_code == 200, r.text

    # When Ana downloads its PDF
    r = await ana.get(f"/api/packages/{v1['id']}/pdf")
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF")

    # Then its text contains "<b>važno</b>" as written
    assert "<b>važno</b>" in pdf_text(r.content)
