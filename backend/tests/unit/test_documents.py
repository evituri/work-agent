"""Package documents: HTML stays text, file names, and photos judged by their content."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.documents import pdf
from app.documents.pdf import file_name, format_date, markdown_to_html
from app.domain import limits
from app.domain.photos import for_model, prepare
from app.errors import ApiError

FILES = Path(__file__).parent.parent / "fixtures" / "files"


def test_raw_html_in_markdown_is_escaped():
    html = markdown_to_html("- Napomena: <b>važno</b>\n\n<script>alert(1)</script>\n")
    assert "<b>" not in html and "<script>" not in html
    assert "&lt;b&gt;važno&lt;/b&gt;" in html


def test_markdown_tables_are_rendered():
    html = markdown_to_html("| Stavka | Količina |\n|---|---:|\n| Pod | 4,5 m² |\n")
    assert "<table>" in html and "4,5 m²" in html


@pytest.mark.parametrize(
    ("title", "version", "expected"),
    [("Ugradbeni ormar", 2, "ugradbeni-ormar-v2.pdf"), ("Keramičarski radovi", 1, "keramicarski-radovi-v1.pdf"),
     ("Đurđevac: žbuka", 3, "durdevac-zbuka-v3.pdf"), ("???", 1, "package-v1.pdf")],
)
def test_pdf_file_names(title, version, expected):
    assert file_name(title, version) == expected


def test_dates_follow_the_projects_language():
    from datetime import UTC, datetime

    moment = datetime(2026, 11, 23, 9, 0, tzinfo=UTC)
    assert format_date(moment, "hr") == "23. 11. 2026."
    assert format_date(moment, "en") == "23 Nov 2026"


def test_photos_are_judged_by_their_content():
    assert prepare((FILES / "bathroom.png").read_bytes()).content_type == "image/png"
    with pytest.raises(ApiError) as caught:
        prepare((FILES / "floor_plan.pdf").read_bytes())
    assert (caught.value.status, caught.value.code) == (415, "unsupported_file_type")
    with pytest.raises(ApiError) as caught:
        prepare(b"\xff\xd8\xff" + b"\0" * limits.PHOTO_MAX_BYTES)
    assert (caught.value.status, caught.value.code) == (413, "file_too_large")


def test_heic_becomes_a_jpeg_of_the_same_size():
    image = prepare((FILES / "bathroom.heic").read_bytes())
    assert (image.content_type, image.suffix) == ("image/jpeg", ".jpg")
    assert image.data.startswith(b"\xff\xd8")
    assert (image.width, image.height) == (300, 200)


def test_the_model_gets_a_jpeg():
    import base64

    data = base64.b64decode(for_model((FILES / "bathroom.png").read_bytes()))
    assert data.startswith(b"\xff\xd8")


def test_a_pdf_never_fetches_an_image_named_in_the_document(monkeypatch):
    asked = []
    refuse = pdf.NoExternalResources.fetch

    def spy(self, url, headers=None):
        asked.append(url)
        return refuse(self, url, headers)

    monkeypatch.setattr(pdf.NoExternalResources, "fetch", spy)
    content = "## Opseg radova\n\n![plan](http://internal-host:8080/secret.png)\n\n- pod 4,5 m² (naveo klijent)\n"
    data = pdf.render_pdf(project_title="Stan", title="Keramičarski radovi", version=1, author="ai",
                          created_at=datetime(2026, 11, 23, 10, tzinfo=timezone.utc), content=content, locale="hr")
    assert data.startswith(b"%PDF")
    assert "http://internal-host:8080/secret.png" in asked


def test_the_url_fetcher_refuses_every_url():
    with pytest.raises(ValueError):
        pdf.NoExternalResources().fetch("http://example.org/a.png")
