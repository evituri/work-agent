"""The FastAPI application (`app.main:app`)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, FastAPI

from app.agents.intake import AgentRuns
from app.api import admin, auth, health, me, packages, projects
from app.api.schemas import ErrorResponse
from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.domain.ratelimit import LoginLinkLimiter
from app.errors import install_error_handlers
from app.llm.base import build_provider
from app.notifications.mailer import Mailer
from app.storage import LocalStorage


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.http = httpx.AsyncClient()
    app.state.mailer = Mailer(settings)
    app.state.llm = build_provider(settings.llm_provider, settings.llm_model)
    app.state.storage = LocalStorage(settings.photo_dir)
    # Fresh rate-limit counters for every start of the app.
    app.state.login_limiter = LoginLinkLimiter(settings.login_links_per_email)
    app.state.agent_runs = AgentRuns()
    try:
        yield
    finally:
        await app.state.agent_runs.shutdown()
        await app.state.http.aclose()
        await engine.dispose()


app = FastAPI(
    title="Renovation planning API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
install_error_handlers(app)

api = APIRouter(
    prefix="/api",
    responses={status: {"model": ErrorResponse} for status in (400, 401, 403, 404, 409, 413, 415, 422, 429)},
)
for module in (health, auth, me, admin, projects, packages):
    api.include_router(module.router)
app.include_router(api)
