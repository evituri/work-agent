"""Work package documents: reading, client edits, versions, PDF."""

import asyncio

from fastapi import APIRouter, Response

from app.api.schemas import PackageIn, PackageOut, VersionList, VersionOut
from app.deps import CurrentUser, Db
from app.documents.pdf import file_name, render_pdf
from app.domain import packages, projects
from app.domain.packages import PackageState

router = APIRouter(prefix="/packages", tags=["packages"])


@router.get("/{package_id}", response_model=PackageOut)
async def get_package(package_id: str, user: CurrentUser, db: Db, version: int | None = None) -> PackageOut:
    package, _ = await packages.get_readable(db, user, projects.parse_id(package_id))
    row = await packages.get_version(db, package, version)
    return PackageOut(**packages.as_json(PackageState(package, row), content=True))


@router.put("/{package_id}", response_model=PackageOut)
async def save_package(package_id: str, body: PackageIn, user: CurrentUser, db: Db) -> PackageOut:
    state = await packages.save_by_client(db, user, projects.parse_id(package_id), body.base_version, body.title,
                                          body.content)
    await db.commit()
    return PackageOut(**packages.as_json(state, content=True))


@router.delete("/{package_id}", status_code=204)
async def delete_package(package_id: str, user: CurrentUser, db: Db) -> Response:
    await packages.delete_by_client(db, user, projects.parse_id(package_id))
    await db.commit()
    return Response(status_code=204)


@router.get("/{package_id}/versions", response_model=VersionList)
async def list_versions(package_id: str, user: CurrentUser, db: Db) -> VersionList:
    package, _ = await packages.get_readable(db, user, projects.parse_id(package_id))
    rows = await packages.list_versions(db, package)
    return VersionList(items=[VersionOut(version=v.version, author=v.author, created_at=v.created_at)  # type: ignore[arg-type]
                              for v in rows])


@router.get("/{package_id}/pdf", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}, "description": "The package version as a PDF"}})
async def download_pdf(package_id: str, user: CurrentUser, db: Db, version: int | None = None) -> Response:
    package, project = await packages.get_readable(db, user, projects.parse_id(package_id))
    row = await packages.get_version(db, package, version)
    pdf = await asyncio.to_thread(
        render_pdf, project_title=project.title, title=row.title, version=row.version, author=row.author,
        created_at=row.created_at, content=row.content, locale=project.locale,
    )
    name = file_name(row.title, row.version)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
