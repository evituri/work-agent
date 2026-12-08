from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.schemas import Health
from app.config import get_settings

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=Health,
    responses={503: {"model": Health, "description": "The database is unreachable"}},
)
async def health(request: Request) -> JSONResponse:
    try:
        async with request.app.state.sessionmaker() as db:
            await db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:  # noqa: BLE001 - any database failure means "error"
        db_status = "error"
    body = Health(status="ok" if db_status == "ok" else "error", db=db_status, llm_provider=get_settings().llm_provider)
    return JSONResponse(body.model_dump(), status_code=200 if db_status == "ok" else 503)
