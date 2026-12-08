"""Magic-link login and server-side sessions.

Tokens and session IDs come from `secrets`; only their keyed hashes are stored.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.domain import users
from app.errors import ApiError
from app.models import LoginToken, Session, User

LINK_LIFETIME = timedelta(minutes=15)
SESSION_LIFETIME = timedelta(days=30)
SESSION_COOKIE = "session"


def _hash(secret_key: str, value: str) -> str:
    return hmac.new(secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def safe_next(path: str | None) -> str | None:
    """`next` is accepted only as a path on our own site: starts with `/`, not `//`."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return None
    if any(ord(c) < 32 for c in path):
        return None
    return path


def login_link(frontend_url: str, locale: str, token: str, next_path: str | None) -> str:
    link = f"{frontend_url}/{locale}/auth/verify?token={token}"
    if next_path:
        link += f"&next={quote(next_path, safe='')}"
    return link


async def issue_login_token(db: AsyncSession, secret_key: str, email: str, locale: str) -> str:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    db.add(LoginToken(token_hash=_hash(secret_key, token), email=email, locale=locale,
                      created_at=now, expires_at=now + LINK_LIFETIME))
    await db.flush()
    return token


async def link_recipient_locale(db: AsyncSession, email: str, page_locale: str) -> str | None:
    """The language of the login link for this email, or None if no link may be sent:
    the user's saved language, or for a whitelisted email without account the page's language."""
    user = await users.get_user_by_email(db, email)
    if user is not None:
        return user.locale
    if await users.is_whitelisted(db, email):
        return page_locale
    return None


async def redeem_login_token(db: AsyncSession, secret_key: str, token: str) -> User:
    """Checks the token, marks it used and returns the user (created if new and whitelisted)."""
    row = await db.scalar(select(LoginToken).where(LoginToken.token_hash == _hash(secret_key, token)))
    if row is None:
        raise ApiError(400, "token_invalid", "Unknown login token")
    if row.used_at is not None:
        raise ApiError(400, "token_used", "This login link was already used")
    now = utcnow()
    if row.expires_at <= now:
        raise ApiError(400, "token_expired", "This login link has expired")

    user = await users.get_user_by_email(db, row.email)
    if user is None:
        if not await users.is_whitelisted(db, row.email):
            raise ApiError(403, "email_not_allowed", "This email may not create an account")
        user = await users.create_user(db, row.email, ["client"], row.locale)

    # Mark used atomically, so two concurrent requests cannot both log in with one link.
    marked = await db.execute(
        update(LoginToken).where(LoginToken.id == row.id, LoginToken.used_at.is_(None)).values(used_at=now)
    )
    if not marked.rowcount:
        raise ApiError(400, "token_used", "This login link was already used")
    return user


async def create_session(db: AsyncSession, secret_key: str, user: User) -> tuple[str, Session]:
    session_id = secrets.token_urlsafe(32)
    now = utcnow()
    session = Session(token_hash=_hash(secret_key, session_id), user_id=user.id,
                      created_at=now, expires_at=now + SESSION_LIFETIME)
    db.add(session)
    await db.flush()
    return session_id, session


async def user_for_session(db: AsyncSession, secret_key: str, session_id: str) -> User | None:
    row = await db.execute(
        select(User)
        .join(Session, Session.user_id == User.id)
        .where(Session.token_hash == _hash(secret_key, session_id), Session.expires_at > utcnow())
    )
    return row.scalar_one_or_none()


async def end_session(db: AsyncSession, secret_key: str, session_id: str) -> None:
    await db.execute(delete(Session).where(Session.token_hash == _hash(secret_key, session_id)))
