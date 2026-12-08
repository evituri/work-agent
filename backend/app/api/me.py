from fastapi import APIRouter

from app.api.schemas import MeUpdate, UserOut
from app.deps import CurrentUser, Db

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserOut)
async def get_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("", response_model=UserOut)
async def update_me(body: MeUpdate, user: CurrentUser, db: Db) -> UserOut:
    fields = body.model_fields_set
    if "name" in fields:
        name = (body.name or "").strip()
        user.name = name or None
    if "locale" in fields and body.locale is not None:
        user.locale = body.locale
    await db.commit()
    return UserOut.model_validate(user)
