"""Email sending with fastapi-mail and Jinja2 templates (one HTML and one text template per
language). Every email carries the `Content-Language` header.

The templates are rendered here rather than by fastapi-mail, whose template environment escapes
HTML in the plain-text part too (a link's `&` would become `&amp;`).
"""

from pathlib import Path
from typing import Any

from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType, MultipartSubtypeEnum
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.config import Settings

TEMPLATES = Path(__file__).parent / "templates"
_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)

SUBJECTS: dict[str, dict[str, str]] = {
    "login": {
        "hr": "Vaša poveznica za prijavu",
        "en": "Your login link",
    },
}


class Mailer:
    def __init__(self, settings: Settings) -> None:
        self._mail = FastMail(
            ConnectionConfig(
                MAIL_USERNAME="",
                MAIL_PASSWORD="",
                MAIL_SERVER=settings.smtp_host,
                MAIL_PORT=settings.smtp_port,
                MAIL_FROM=settings.mail_from,
                MAIL_STARTTLS=False,
                MAIL_SSL_TLS=False,
                USE_CREDENTIALS=False,
                VALIDATE_CERTS=False,
            )
        )

    async def send(self, *, to: str, template: str, locale: str, data: dict[str, Any]) -> None:
        # multipart/alternative: plain text first, HTML last (the preferred part).
        message = MessageSchema(
            subject=SUBJECTS[template][locale],
            recipients=[to],
            body=_env.get_template(f"{template}.{locale}.txt").render(**data),
            subtype=MessageType.plain,
            alternative_body=_env.get_template(f"{template}.{locale}.html").render(**data),
            multipart_subtype=MultipartSubtypeEnum.alternative,
            headers={"Content-Language": locale},
        )
        await self._mail.send_message(message)
