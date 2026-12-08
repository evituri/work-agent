"""A package version as a PDF (WeasyPrint), from markdown via markdown-it-py with HTML switched off,
so raw HTML in a document shows as text."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown_it import MarkdownIt
from slugify import slugify
from weasyprint import HTML
from weasyprint.urls import URLFetcher

TIME_ZONE = ZoneInfo("Europe/Zagreb")

_markdown = MarkdownIt("commonmark", {"html": False}).enable("table").enable("strikethrough")
_templates = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)

LABELS = {
    "hr": {"version": "Verzija", "project": "Projekt", "author_ai": "napisao AI asistent", "author_client": "uredio klijent",
           "disclosure": "Dokument je napisao AI asistent prema razgovoru s klijentom. Provjerite mjere prije početka radova."},
    "en": {"version": "Version", "project": "Project", "author_ai": "written by the AI assistant", "author_client": "edited by the client",
           "disclosure": "This document was written by an AI assistant from the conversation with the client. Check the measurements before work starts."},
}


def markdown_to_html(text: str) -> str:
    """Markdown as HTML; raw HTML in the text is escaped, never rendered."""
    return _markdown.render(text)


def file_name(title: str, version: int) -> str:
    return f"{slugify(title) or 'package'}-v{version}.pdf"


def format_date(moment: datetime, locale: str) -> str:
    local = moment.astimezone(TIME_ZONE)
    if locale == "hr":
        return f"{local.day}. {local.month}. {local.year}."
    return local.strftime("%d %b %Y").lstrip("0")


class NoExternalResources(URLFetcher):
    """The PDF needs only its inline content: no image or stylesheet named in a document is ever
    fetched, so document text cannot make the server request a URL."""

    def fetch(self, url, headers=None):
        raise ValueError(f"External resources are not loaded: {url}")


def render_pdf(*, project_title: str, title: str, version: int, author: str, created_at: datetime, content: str,
               locale: str) -> bytes:
    labels = LABELS.get(locale, LABELS["en"])
    html = _templates.get_template("package.html").render(
        lang=locale,
        labels=labels,
        project_title=project_title,
        title=title,
        version=version,
        author=labels["author_ai"] if author == "ai" else labels["author_client"],
        date=format_date(created_at, locale),
        body=markdown_to_html(content),
    )
    return HTML(string=html, url_fetcher=NoExternalResources()).write_pdf()
