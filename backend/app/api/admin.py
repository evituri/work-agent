from fastapi import APIRouter, Response

from app.api.schemas import UserList, UserOut, WhitelistAdd, WhitelistAddResult, WhitelistEntryOut, WhitelistList
from app.deps import AdminUser, Db
from app.domain import users
from app.errors import ApiError

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=UserList)
async def list_users(_: AdminUser, db: Db) -> UserList:
    return UserList(items=[UserOut.model_validate(u) for u in await users.list_users(db)])


@router.get("/whitelist", response_model=WhitelistList)
async def get_whitelist(_: AdminUser, db: Db) -> WhitelistList:
    return WhitelistList(items=[
        WhitelistEntryOut(email=e.email, added_at=e.added_at, added_by=e.added_by, has_account=has_account)
        for e, has_account in await users.list_whitelist(db)
    ])


@router.post("/whitelist", response_model=WhitelistAddResult)
async def add_whitelist(body: WhitelistAdd, admin: AdminUser, db: Db) -> WhitelistAddResult:
    added, already = await users.add_to_whitelist(db, body.emails, added_by=admin.email)
    await db.commit()
    return WhitelistAddResult(added=added, already_listed=already)


@router.delete("/whitelist/{email}", status_code=204)
async def remove_whitelist(email: str, _: AdminUser, db: Db) -> Response:
    if not await users.remove_from_whitelist(db, email):
        raise ApiError(404, "not_found", "This address is not on the whitelist")
    await db.commit()
    return Response(status_code=204)
