"""Work packages and their versions. Every save is a new version; a deleted package keeps its
versions but can no longer be reached."""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.domain import projects
from app.errors import ApiError
from app.models import Package, PackageVersion, Project, User


@dataclass
class PackageState:
    package: Package
    version: PackageVersion  # the latest one


def as_json(state: PackageState, *, content: bool) -> dict:
    data = {
        "id": state.package.id,
        "project_id": state.package.project_id,
        "number": state.package.number,
        "title": state.version.title,
        "version": state.version.version,
        "author": state.version.author,
        "created_at": state.version.created_at,
    }
    if content:
        data["content"] = state.version.content
    return data


async def latest_version(db: AsyncSession, package_id: uuid.UUID) -> PackageVersion:
    return (await db.scalars(
        select(PackageVersion).where(PackageVersion.package_id == package_id).order_by(PackageVersion.version.desc()).limit(1)
    )).one()


async def list_current(db: AsyncSession, project_id: uuid.UUID) -> list[PackageState]:
    """The project's packages that are not deleted, by number, each with its latest version."""
    latest = (
        select(PackageVersion.package_id, func.max(PackageVersion.version).label("version"))
        .group_by(PackageVersion.package_id)
        .subquery()
    )
    rows = await db.execute(
        select(Package, PackageVersion)
        .join(latest, latest.c.package_id == Package.id)
        .join(PackageVersion, (PackageVersion.package_id == Package.id) & (PackageVersion.version == latest.c.version))
        .where(Package.project_id == project_id, Package.deleted_at.is_(None))
        .order_by(Package.number)
    )
    return [PackageState(package, version) for package, version in rows.all()]


async def next_number(db: AsyncSession, project_id: uuid.UUID) -> int:
    """Numbers are never reused, so deleted packages count too."""
    highest = await db.scalar(select(func.max(Package.number)).where(Package.project_id == project_id))
    return (highest or 0) + 1


async def get_readable(db: AsyncSession, user: User, package_id: uuid.UUID, *, lock_project: bool = False) -> tuple[Package, Project]:
    package = await db.scalar(select(Package).where(Package.id == package_id))
    if package is None or package.deleted_at is not None:
        raise projects.not_found()
    project = await projects.get_readable(db, user, package.project_id, lock=lock_project)
    if lock_project:
        # Re-read after the project lock: a delete may have happened meanwhile.
        await db.refresh(package)
        if package.deleted_at is not None:
            raise projects.not_found()
    return package, project


async def get_version(db: AsyncSession, package: Package, version: int | None) -> PackageVersion:
    if version is None:
        return await latest_version(db, package.id)
    row = await db.scalar(
        select(PackageVersion).where(PackageVersion.package_id == package.id, PackageVersion.version == version)
    )
    if row is None:
        raise projects.not_found()
    return row


async def list_versions(db: AsyncSession, package: Package) -> list[PackageVersion]:
    return list(await db.scalars(
        select(PackageVersion).where(PackageVersion.package_id == package.id).order_by(PackageVersion.version.desc())
    ))


def add_version(db: AsyncSession, package: Package, number: int, title: str, content: str, author: str) -> PackageVersion:
    row = PackageVersion(package_id=package.id, version=number, title=title, content=content, author=author,
                         created_at=utcnow())
    db.add(row)
    return row


async def save_by_client(db: AsyncSession, user: User, package_id: uuid.UUID, base_version: int, title: str,
                         content: str) -> PackageState:
    """A client save: refused while the agent works, or if a newer version exists than the one it is based on."""
    package, project = await get_readable(db, user, package_id, lock_project=True)
    projects.check_owner(user, project)
    projects.check_agent_idle(project)
    current = await latest_version(db, package.id)
    if base_version != current.version:
        raise ApiError(409, "version_conflict", "A newer version of this package exists",
                       {"latest_version": current.version})
    row = add_version(db, package, current.version + 1, title, content, "client")
    projects.touch(project)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise ApiError(409, "version_conflict", "A newer version of this package exists") from None
    return PackageState(package, row)


async def delete_by_client(db: AsyncSession, user: User, package_id: uuid.UUID) -> None:
    package, project = await get_readable(db, user, package_id, lock_project=True)
    projects.check_owner(user, project)
    projects.check_agent_idle(project)
    package.deleted_at = utcnow()
    projects.touch(project)
    await db.flush()
