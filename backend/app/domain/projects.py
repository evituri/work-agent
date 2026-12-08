"""Projects: who may see and change them, the panel, and the project summary."""

import uuid
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.errors import ApiError
from app.models import Package, PackageVersion, Photo, Project, User

# An answer that has not ended after this long is treated as gone (e.g. the server restarted),
# so the project does not stay locked. Longer than any answer may take (see the agent's timeout).
AGENT_RUN_STALE_AFTER = timedelta(minutes=20)


def not_found() -> ApiError:
    return ApiError(404, "not_found", "Not found")


def parse_id(value: str) -> uuid.UUID:
    """A path ID; anything that is not a UUID does not exist."""
    try:
        return uuid.UUID(value)
    except ValueError:
        raise not_found() from None


def is_admin(user: User) -> bool:
    return "admin" in user.roles


def can_read(user: User, project: Project) -> bool:
    return project.owner_id == user.id or is_admin(user)


def check_owner(user: User, project: Project) -> None:
    """Only the owner changes anything; an admin who is not the owner reads only."""
    if project.owner_id != user.id:
        if is_admin(user):
            raise ApiError(403, "forbidden", "Admins can only read projects")
        raise not_found()


async def get_readable(db: AsyncSession, user: User, project_id: uuid.UUID, *, lock: bool = False) -> Project:
    """The project, if the user is its owner or an admin; 404 for everyone else."""
    query = select(Project).where(Project.id == project_id)
    if lock:
        query = query.with_for_update()
    project = await db.scalar(query)
    if project is None or not can_read(user, project):
        raise not_found()
    return project


async def get_owned(db: AsyncSession, user: User, project_id: uuid.UUID, *, lock: bool = False) -> Project:
    """The project for a change: 404 for strangers, 403 for an admin who is not the owner."""
    project = await get_readable(db, user, project_id, lock=lock)
    check_owner(user, project)
    return project


def agent_is_working(project: Project) -> bool:
    started = project.agent_started_at
    return started is not None and started > utcnow() - AGENT_RUN_STALE_AFTER


def check_agent_idle(project: Project) -> None:
    if agent_is_working(project):
        raise ApiError(409, "agent_working", "The agent is answering a message in this project")


async def claim_agent(db: AsyncSession, project_id: uuid.UUID) -> bool:
    """Marks the agent as working on the project, unless it already is. Atomic."""
    now = utcnow()
    result = await db.execute(
        update(Project)
        .where(Project.id == project_id)
        .where(or_(Project.agent_started_at.is_(None), Project.agent_started_at <= now - AGENT_RUN_STALE_AFTER))
        .values(agent_started_at=now, updated_at=now)
        .returning(Project.id)
    )
    return result.scalar_one_or_none() is not None


async def release_agent(db: AsyncSession, project_id: uuid.UUID) -> None:
    await db.execute(update(Project).where(Project.id == project_id).values(agent_started_at=None))


async def create_project(db: AsyncSession, owner: User, title: str, city: str | None) -> Project:
    now = utcnow()
    project = Project(owner_id=owner.id, title=title, city=city, locale=owner.locale, facts=[],
                      open_questions=[], created_at=now, updated_at=now)
    db.add(project)
    await db.flush()
    return project


async def list_for_owner(db: AsyncSession, owner: User) -> list[Project]:
    query = select(Project).where(Project.owner_id == owner.id).order_by(Project.updated_at.desc(), Project.id)
    return list(await db.scalars(query))


async def summaries(db: AsyncSession, projects: Sequence[Project]) -> list[dict[str, Any]]:
    """The project JSON (contract shape) for each project, with photo count and package titles."""
    ids = [p.id for p in projects]
    if not ids:
        return []
    photo_counts = dict(
        (await db.execute(select(Photo.project_id, func.count()).where(Photo.project_id.in_(ids)).group_by(Photo.project_id))).all()
    )
    latest = (
        select(PackageVersion.package_id, func.max(PackageVersion.version).label("version"))
        .group_by(PackageVersion.package_id)
        .subquery()
    )
    rows = await db.execute(
        select(Package.project_id, PackageVersion.title)
        .join(latest, latest.c.package_id == Package.id)
        .join(PackageVersion, (PackageVersion.package_id == Package.id) & (PackageVersion.version == latest.c.version))
        .where(Package.project_id.in_(ids), Package.deleted_at.is_(None))
        .order_by(Package.project_id, Package.number)
    )
    titles: dict[uuid.UUID, list[str]] = {}
    for project_id, title in rows.all():
        titles.setdefault(project_id, []).append(title)
    return [
        {
            "id": p.id,
            "title": p.title,
            "city": p.city,
            "locale": p.locale,
            "created_at": p.created_at,
            "updated_at": p.updated_at,
            "photo_count": photo_counts.get(p.id, 0),
            "package_titles": titles.get(p.id, []),
            "open_question_count": len(p.open_questions or []),
        }
        for p in projects
    ]


def touch(project: Project) -> None:
    project.updated_at = utcnow()
