"""Photos in the chat: what is accepted, how iPhone photos are stored, and that the agent sees them."""

from io import BytesIO
from pathlib import Path

from PIL import Image

ANA = "ana@example.com"
FILES = Path(__file__).parent.parent / "fixtures" / "files"
# bathroom.heic is 300 x 200 pixels (backend/tests/fixtures/files).
HEIC_SIZE = (300, 200)


def image_blocks(request) -> list[dict]:
    blocks = []
    for message in request.get("messages") or []:
        content = message.get("content")
        if isinstance(content, list):
            blocks += [b for b in content if isinstance(b, dict) and b.get("type") == "image"]
    return blocks


async def test_the_agent_sees_the_photos(user_client, new_project, upload_photo, use_scenario, send_message, llm_calls):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    pid = project["id"]

    # Given Ana uploaded a JPEG photo to the project
    r = await upload_photo(ana, pid, "bathroom.jpg")
    assert r.status_code == 201
    photo_id = r.json()["id"]

    # When Ana sends "Ovo je trenutno stanje" with that photo
    await use_scenario("photo_reply")
    status, events = await send_message(ana, pid, "Ovo je trenutno stanje", photo_ids=[photo_id])
    assert status == 200 and events[-1][0] == "done", events

    # Then the request to the AI contains the image
    calls = await llm_calls()
    assert calls, "the AI received no request"
    images = image_blocks(calls[0]["request"])
    assert images, "the request to the AI has no image"
    assert images[0]["source"]["data"], images[0]

    # And Ana's message in the history lists the photo
    r = await ana.get(f"/api/projects/{pid}/messages")
    mine = [m for m in r.json()["items"] if m["role"] == "user"]
    assert len(mine) == 1
    assert mine[0]["text"] == "Ovo je trenutno stanje"
    assert mine[0]["photo_ids"] == [photo_id]


async def test_iphone_photos_are_converted_to_jpeg(user_client, new_project, upload_photo):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")

    # When Ana uploads a HEIC photo
    r = await upload_photo(ana, project["id"], "bathroom.heic")

    # Then it is accepted, and fetching it returns a JPEG with the same width and height
    assert r.status_code == 201, r.text
    r = await ana.get(f"/api/photos/{r.json()['id']}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/jpeg")
    with Image.open(BytesIO(r.content)) as image:
        assert image.format == "JPEG"
        assert image.size == HEIC_SIZE


async def test_wrong_or_oversized_files_are_rejected(user_client, new_project, upload_photo):
    ana = await user_client(ANA)
    project = await new_project(ana, title="Kupaonica", city="Zagreb")
    pid = project["id"]

    # When Ana uploads a PDF, and then a 16 MB JPEG
    pdf = await upload_photo(ana, pid, "floor_plan.pdf")
    jpeg = (FILES / "bathroom.jpg").read_bytes()
    big = jpeg + b"\0" * (16 * 1024 * 1024 - len(jpeg))
    too_big = await upload_photo(ana, pid, "big.jpg", content=big)

    # Then the answers are 415 unsupported_file_type and 413 file_too_large
    assert pdf.status_code == 415
    assert pdf.json()["error"]["code"] == "unsupported_file_type"
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "file_too_large"

    # And the project has no photos
    r = await ana.get(f"/api/projects/{pid}")
    assert r.json()["photo_count"] == 0
