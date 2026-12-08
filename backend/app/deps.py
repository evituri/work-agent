"""FastAPI dependencies. The import paths of get_llm_provider, get_mailer and get_storage are
part of the app's public interface."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.domain import auth
from app.errors import ApiError
from app.llm.base import LLMProvider
from app.models import User
from app.notifications.mailer import Mailer
from app.storage import Storage


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """A database session; endpoints that write commit explicitly before they answer."""
    async with request.app.state.sessionmaker() as session:
        yield session


def get_llm_provider(request: Request) -> LLMProvider:
    return request.app.state.llm


def get_mailer(request: Request) -> Mailer:
    return request.app.state.mailer


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


Db = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


async def get_current_user(request: Request, db: Db, settings: AppSettings) -> User:
    session_id = request.cookies.get(auth.SESSION_COOKIE)
    user = await auth.user_for_session(db, settings.session_secret, session_id) if session_id else None
    if user is None:
        raise ApiError(401, "not_authenticated", "Login required")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> User:
    if "admin" not in user.roles:
        raise ApiError(403, "forbidden", "Admins only")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
