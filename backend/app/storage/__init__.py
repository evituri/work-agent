"""Photo storage behind an interface; the local implementation writes to a Docker volume."""

import uuid
from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    async def save(self, data: bytes, suffix: str) -> str: ...

    async def read(self, key: str) -> bytes: ...


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("invalid storage key")
        return path

    async def save(self, data: bytes, suffix: str) -> str:
        key = f"{uuid.uuid4().hex}{suffix}"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    async def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()
