"""Projects, their panel, photos and chat."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from fastapi.sse import KEEPALIVE_COMMENT, format_sse_event
from sqlalchemy import select

from app.agents.intake import IntakeAgent
from app.api.schemas import (
    MessageIn,
    MessageList,
    MessageOut,
    PackageList,
    PackageSummary,
    PanelOut,
    PhotoOut,
    ProjectIn,
    ProjectList,
    ProjectOut,
)
from app.deps import AppSettings, CurrentUser, Db, get_llm_provider, get_storage
from app.domain import limits, packages, photos, projects
from app.errors import ApiError
from app.llm.base import LLMProvider
from app.models import ChatMessage
from app.storage import Storage

router = APIRouter(tags=["projects"])

# Seconds without an event after which the stream sends a comment, so proxies keep it open.
KEEPALIVE_SECONDS = 15
# Read in pieces; one byte more than allowed is enough to know a file is too large.
_READ_CHUNK = 1024 * 1024

Llm = Annotated[LLMProvider, Depends(get_llm_provider)]
PhotoStorage = Annotated[Storage, Depends(get_storage)]


async def _project_out(db: Db, project: Any) -> ProjectOut:
    return ProjectOut(**(await projects.summaries(db, [project]))[0])


@router.post("/projects", status_code=201, response_model=ProjectOut)
async def create_project(body: ProjectIn, user: CurrentUser, db: Db) -> ProjectOut:
    if "client" not in user.roles:
        raise ApiError(403, "forbidden", "Only clients create projects")
    project = await projects.create_project(db, user, body.title, body.city)
    await db.commit()
    return await _project_out(db, project)


@router.get("/projects", response_model=ProjectList)
async def list_projects(user: CurrentUser, db: Db) -> ProjectList:
    rows = await projects.summaries(db, await projects.list_for_owner(db, user))
    return ProjectList(items=[ProjectOut(**r) for r in rows])


@router.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project(project_id: str, user: CurrentUser, db: Db) -> ProjectOut:
    project = await projects.get_readable(db, user, projects.parse_id(project_id))
    return await _project_out(db, project)


@router.get("/projects/{project_id}/panel", response_model=PanelOut)
async def get_panel(project_id: str, user: CurrentUser, db: Db) -> PanelOut:
    project = await projects.get_readable(db, user, projects.parse_id(project_id))
    return PanelOut(facts=project.facts or [], open_questions=project.open_questions or [])


@router.get("/projects/{project_id}/packages", response_model=PackageList)
async def list_packages(project_id: str, user: CurrentUser, db: Db) -> PackageList:
    project = await projects.get_readable(db, user, projects.parse_id(project_id))
    states = await packages.list_current(db, project.id)
    return PackageList(items=[PackageSummary(**packages.as_json(s, content=False)) for s in states])


# --------------------------------------------------------------------------- photos


async def _read_limited(file: UploadFile) -> bytes:
    data = bytearray()
    while chunk := await file.read(_READ_CHUNK):
        data += chunk
        if len(data) > limits.PHOTO_MAX_BYTES:
            raise photos.too_large()
    return bytes(data)


@router.post("/projects/{project_id}/photos", status_code=201, response_model=PhotoOut)
async def upload_photo(project_id: str, user: CurrentUser, db: Db, storage: PhotoStorage,
                       file: Annotated[UploadFile, File()]) -> PhotoOut:
    project = await projects.get_owned(db, user, projects.parse_id(project_id), lock=True)
    data = await _read_limited(file)
    photo = await photos.add_photo(db, storage, project, data)
    await db.commit()
    return PhotoOut(id=photo.id, content_type=photo.content_type, width=photo.width, height=photo.height,
                    created_at=photo.created_at)


@router.get("/photos/{photo_id}", response_class=Response,
            responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}}})
async def get_photo(photo_id: str, user: CurrentUser, db: Db, storage: PhotoStorage) -> Response:
    photo = await photos.get_photo(db, projects.parse_id(photo_id))
    if photo is None:
        raise projects.not_found()
    await projects.get_readable(db, user, photo.project_id)
    data = await storage.read(photo.storage_key)
    return Response(content=data, media_type=photo.content_type, headers={"Cache-Control": "private, max-age=86400"})


# --------------------------------------------------------------------------- chat


@router.get("/projects/{project_id}/messages", response_model=MessageList)
async def list_messages(project_id: str, user: CurrentUser, db: Db) -> MessageList:
    project = await projects.get_readable(db, user, projects.parse_id(project_id))
    rows = await db.scalars(select(ChatMessage).where(ChatMessage.project_id == project.id).order_by(ChatMessage.seq))
    return MessageList(
        items=[MessageOut(id=m.id, role=m.role, text=m.text, photo_ids=m.photo_ids, created_at=m.created_at)  # type: ignore[arg-type]
               for m in rows],
        agent_working=projects.agent_is_working(project),
    )


def _parse_photo_ids(raw: list[str]) -> list[tuple[int, uuid.UUID | None]]:
    """Each value with its position; None where the value is not an ID."""
    parsed: list[tuple[int, uuid.UUID | None]] = []
    for index, value in enumerate(raw):
        try:
            parsed.append((index, uuid.UUID(value)))
        except (ValueError, TypeError, AttributeError):
            parsed.append((index, None))
    return parsed


async def _events(queue: asyncio.Queue[tuple[str, dict[str, Any]]]) -> AsyncIterator[bytes]:
    while True:
        try:
            name, data = await asyncio.wait_for(queue.get(), KEEPALIVE_SECONDS)
        except TimeoutError:
            yield KEEPALIVE_COMMENT
            continue
        yield format_sse_event(event=name, data_str=json.dumps(data, ensure_ascii=False))
        if name in ("done", "error"):
            return


@router.post(
    "/projects/{project_id}/messages",
    response_class=StreamingResponse,
    responses={200: {"description": "Events: delta, panel, package, done, error", "content": {"text/event-stream": {}}}},
)
async def send_message(project_id: str, body: MessageIn, request: Request, user: CurrentUser, db: Db,
                       settings: AppSettings, llm: Llm, storage: PhotoStorage) -> StreamingResponse:
    project = await projects.get_owned(db, user, projects.parse_id(project_id))
    parsed = _parse_photo_ids(body.photo_ids)
    found = await photos.photos_of_project(db, project.id, [i for _, i in parsed if i is not None])
    unknown = [index for index, photo_id in parsed if photo_id not in found]
    if unknown:
        fields = [{"field": f"photo_ids[{i}]", "code": "unknown_photo"} for i in unknown]
        raise ApiError(422, "validation_error", "Request validation failed", {"fields": fields})
    ids = list(dict.fromkeys(i for _, i in parsed if i is not None))
    if not await projects.claim_agent(db, project.id):
        raise ApiError(409, "agent_working", "The agent is answering a message in this project")
    db.add(ChatMessage(project_id=project.id, role="user", text=body.text, photo_ids=ids))
    await db.commit()

    agent = IntakeAgent(request.app.state.sessionmaker, llm, storage, settings.knowledge_dir)
    queue = request.app.state.agent_runs.start(agent, project.id)
    return StreamingResponse(
        _events(queue),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
