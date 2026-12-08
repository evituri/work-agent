"""The intake agent: answers a client's chat message, streaming the text, and changes the
project's panel and work packages through tools.

The answer runs as a background task (so it finishes even if the browser goes away) and reports
its events to whoever listens. All changes are saved together when the answer ends successfully;
a failed answer saves nothing but the client's message, which was saved when it was accepted.
"""

import asyncio
import copy
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents import instructions
from app.agents.tools import run_tool, tool_specs
from app.agents.workspace import WorkPackage, Workspace
from app.api.schemas import PanelOut
from app.db import utcnow
from app.domain import limits, packages, photos, projects
from app.llm.base import LLMProvider
from app.llm.types import Done, ImagePart, LLMError, Message, TextDelta, TextPart, ToolResult
from app.models import ChatMessage, Package, Photo, Project
from app.storage import Storage

log = logging.getLogger(__name__)

# Photos the model sees again with every request: the most recent ones of the conversation.
IMAGES_PER_REQUEST = 10
# An answer that takes longer than this fails (and the project is unlocked).
ANSWER_TIMEOUT_SECONDS = 15 * 60

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]


class AnswerFailed(Exception):
    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code


class IntakeAgent:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], llm: LLMProvider, storage: Storage,
                 knowledge_dir: str) -> None:
        self.sessionmaker = sessionmaker
        self.llm = llm
        self.storage = storage
        self.knowledge_dir = knowledge_dir

    async def answer(self, project_id: uuid.UUID, emit: Emit) -> None:
        """Answers the project's latest client message. Always ends with `done` or `error`,
        and always unlocks the project."""
        try:
            try:
                async with asyncio.timeout(ANSWER_TIMEOUT_SECONDS):
                    workspace, messages = await self._load(project_id)
                    text = await self._run(workspace, messages, emit)
                    message_id = await self._save(project_id, workspace, text)
            except AnswerFailed as exc:
                log.warning("Answer failed (%s): %s", exc.code, exc)
                await self._unlock(project_id)
                await emit("error", {"code": exc.code})
                return
            except Exception:
                log.exception("Answer failed")
                await self._unlock(project_id)
                await emit("error", {"code": "ai_failed"})
                return
        except asyncio.CancelledError:
            await asyncio.shield(self._unlock(project_id))
            raise
        if workspace.panel_changed():
            panel = PanelOut(facts=workspace.facts, open_questions=workspace.open_questions)  # type: ignore[arg-type]
            await emit("panel", panel.model_dump(mode="json"))
        for package in workspace.changed_packages():
            await emit("package", {"id": str(package.id), "title": package.title, "version": package.version})
        await emit("done", {"message_id": str(message_id)})

    # ------------------------------------------------------------------ steps

    async def _load(self, project_id: uuid.UUID) -> tuple[Workspace, list[Message]]:
        async with self.sessionmaker() as db:
            project = await db.get(Project, project_id)
            if project is None:
                raise AnswerFailed("ai_failed", "the project no longer exists")
            current = await packages.list_current(db, project_id)
            workspace = Workspace(
                locale=project.locale,
                title=project.title,
                city=project.city,
                facts=copy.deepcopy(project.facts or []),
                open_questions=list(project.open_questions or []),
                packages={
                    s.package.number: WorkPackage(number=s.package.number, title=s.version.title,
                                                  content=s.version.content, id=s.package.id,
                                                  version=s.version.version)
                    for s in current
                },
                next_number=await packages.next_number(db, project_id),
            )
            history = list(await db.scalars(
                select(ChatMessage).where(ChatMessage.project_id == project_id).order_by(ChatMessage.seq)
            ))
            photo_rows = await photos.photos_of_project(db, project_id, [i for m in history for i in m.photo_ids])
        return workspace, await self._messages(history, photo_rows)

    async def _messages(self, history: list[ChatMessage], photo_rows: dict[uuid.UUID, Photo]) -> list[Message]:
        """The conversation for the model: client messages with their photos (the most recent
        ones as images), the agent's earlier answers as text. Consecutive turns of the same
        role (after a failed answer) are joined."""
        recent: list[uuid.UUID] = []
        for message in reversed(history):
            for photo_id in reversed(message.photo_ids):
                if photo_id in photo_rows and photo_id not in recent and len(recent) < IMAGES_PER_REQUEST:
                    recent.append(photo_id)
        result: list[Message] = []
        for message in history:
            parts: list[Any] = []
            if message.role == "user":
                for photo_id in message.photo_ids:
                    if photo_id in recent:
                        data = await self.storage.read(photo_rows[photo_id].storage_key)
                        image = await asyncio.to_thread(photos.for_model, data)
                        parts.append(ImagePart(media_type="image/jpeg", data=image))
                    elif photo_id in photo_rows:
                        parts.append(TextPart(text="[An earlier photo, not shown again.]"))
            if message.text:
                parts.append(TextPart(text=message.text))
            if not parts:
                continue
            role = "user" if message.role == "user" else "assistant"
            if result and result[-1].role == role:
                result[-1].content.extend(parts)
            else:
                result.append(Message(role=role, content=parts))
        if not result or result[-1].role != "user":
            raise AnswerFailed("ai_failed", "there is no client message to answer")
        return result

    async def _run(self, workspace: Workspace, messages: list[Message], emit: Emit) -> str:
        """The tool loop. Returns the answer's text."""
        base = instructions.base_instructions(self.knowledge_dir)
        tools = tool_specs()
        texts: list[str] = []
        for _ in range(limits.MODEL_REQUESTS_PER_ANSWER):
            system = instructions.system_prompt(base, workspace, utcnow().date().isoformat())
            result = None
            started = False
            try:
                async for event in self.llm.stream_chat(messages, tools, system):
                    if isinstance(event, TextDelta) and event.text:
                        if not started and texts:
                            await emit("delta", {"text": "\n\n"})
                        started = True
                        await emit("delta", {"text": event.text})
                    elif isinstance(event, Done):
                        result = event.result
            except LLMError as exc:
                raise AnswerFailed("ai_failed", str(exc)) from exc
            if result is None:
                raise AnswerFailed("ai_failed", "the model gave no answer")
            if result.text:
                texts.append(result.text)
            if not result.tool_calls:
                if result.stop_reason != "end_turn":
                    raise AnswerFailed("ai_failed", f"the answer stopped: {result.stop_reason}")
                return "\n\n".join(texts)
            now = utcnow()
            results: list[ToolResult] = [run_tool(workspace, call, now) for call in result.tool_calls]
            messages.append(result.as_message())
            messages.append(Message(role="user", content=list(results)))
        raise AnswerFailed("ai_loop_limit", f"no answer after {limits.MODEL_REQUESTS_PER_ANSWER} model requests")

    async def _save(self, project_id: uuid.UUID, workspace: Workspace, text: str) -> uuid.UUID:
        """Saves everything the answer changed, as one transaction, and unlocks the project."""
        async with self.sessionmaker() as db:
            project = await db.scalar(select(Project).where(Project.id == project_id).with_for_update())
            if project is None:
                raise AnswerFailed("ai_failed", "the project no longer exists")
            now = utcnow()
            if workspace.panel_changed():
                project.facts = copy.deepcopy(workspace.facts)
                project.open_questions = list(workspace.open_questions)
            for work in workspace.changed_packages():
                if work.created:
                    package = Package(project_id=project_id, number=work.number, created_at=now)
                    db.add(package)
                    await db.flush()
                    work.id, work.version = package.id, 1
                else:
                    package = await db.get(Package, work.id)
                    if package is None or package.deleted_at is not None:
                        continue
                    work.version = (await packages.latest_version(db, package.id)).version + 1
                packages.add_version(db, package, work.version, work.title, work.content, "ai")
            message = ChatMessage(project_id=project_id, role="assistant", text=text, photo_ids=[], created_at=now)
            db.add(message)
            project.updated_at = now
            project.agent_started_at = None
            await db.commit()
            return message.id

    async def _unlock(self, project_id: uuid.UUID) -> None:
        try:
            async with self.sessionmaker() as db:
                await projects.release_agent(db, project_id)
                await db.commit()
        except Exception:
            log.exception("Unlocking the project after a failed answer failed")


class AgentRuns:
    """Answers running in the background, so an answer ends and is saved even if nobody listens."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, agent: IntakeAgent, project_id: uuid.UUID) -> asyncio.Queue[tuple[str, dict[str, Any]]]:
        queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()

        async def emit(name: str, data: dict[str, Any]) -> None:
            queue.put_nowait((name, data))

        task = asyncio.create_task(agent.answer(project_id, emit), name=f"answer-{project_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return queue

    async def shutdown(self, timeout: float = 30) -> None:
        """Waits a little for running answers, then cancels them (which unlocks their projects)."""
        if not self._tasks:
            return
        _, pending = await asyncio.wait(set(self._tasks), timeout=timeout)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
