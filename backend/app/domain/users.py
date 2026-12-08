"""Users, roles and the whitelist."""

from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, WhitelistEntry
from app.validation import DEFAULT_LOCALE, normalize_email

ROLES = ("admin", "client", "contractor")


def clean_roles(roles: Iterable[str]) -> list[str]:
    """Deduplicated and sorted alphabetically; unknown roles raise ValueError."""
    result = sorted({r.strip() for r in roles if r.strip()})
    unknown = [r for r in result if r not in ROLES]
    if unknown:
        raise ValueError(f"unknown roles: {', '.join(unknown)}")
    return result


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == normalize_email(email)))


async def create_user(db: AsyncSession, email: str, roles: Iterable[str], locale: str = DEFAULT_LOCALE,
                      name: str | None = None) -> User:
    user = User(email=normalize_email(email), roles=clean_roles(roles), locale=locale, name=name)
    db.add(user)
    await db.flush()
    return user


async def upsert_user(db: AsyncSession, email: str, *, roles: Iterable[str], add_roles: bool = False,
                      locale: str | None = None, name: str | None = None) -> User:
    """Creates the user, or updates an existing one. Skips the whitelist (admin-created users).

    `add_roles=True` adds the roles to the existing ones instead of replacing them.
    """
    user = await get_user_by_email(db, email)
    if user is None:
        return await create_user(db, email, roles, locale or DEFAULT_LOCALE, name)
    user.roles = clean_roles([*user.roles, *roles] if add_roles else roles)
    if locale is not None:
        user.locale = locale
    if name is not None:
        user.name = name
    await db.flush()
    return user


async def list_users(db: AsyncSession) -> list[User]:
    return list(await db.scalars(select(User).order_by(User.email)))


async def is_whitelisted(db: AsyncSession, email: str) -> bool:
    return await db.get(WhitelistEntry, normalize_email(email)) is not None


async def list_whitelist(db: AsyncSession) -> list[tuple[WhitelistEntry, bool]]:
    """Entries ordered by email, each with whether an account exists for it."""
    rows = await db.execute(
        select(WhitelistEntry, User.id.is_not(None))
        .outerjoin(User, User.email == WhitelistEntry.email)
        .order_by(WhitelistEntry.email)
    )
    return [(entry, bool(has_account)) for entry, has_account in rows.all()]


async def add_to_whitelist(db: AsyncSession, emails: Iterable[str], added_by: str) -> tuple[list[str], list[str]]:
    """Returns (added, already_listed). Addresses must already be validated."""
    added: list[str] = []
    already: list[str] = []
    for email in dict.fromkeys(normalize_email(e) for e in emails):
        if await db.get(WhitelistEntry, email) is not None:
            already.append(email)
        else:
            db.add(WhitelistEntry(email=email, added_by=added_by))
            added.append(email)
    await db.flush()
    return added, already


async def remove_from_whitelist(db: AsyncSession, email: str) -> bool:
    result = await db.execute(delete(WhitelistEntry).where(WhitelistEntry.email == normalize_email(email)))
    return bool(result.rowcount)
