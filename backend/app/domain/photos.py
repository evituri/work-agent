"""Photos: accepted by their content (JPEG, PNG, WebP, HEIC/HEIF), iPhone HEIC converted to JPEG."""

import base64
import uuid
from dataclasses import dataclass
from io import BytesIO

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.domain import limits
from app.errors import ApiError
from app.models import Photo, Project
from app.storage import Storage

pillow_heif.register_heif_opener()

# Pillow's format name -> what is stored. HEIF (iPhone photos) is converted to JPEG.
_KEPT = {"JPEG": ("image/jpeg", ".jpg"), "PNG": ("image/png", ".png"), "WEBP": ("image/webp", ".webp")}
_CONVERTED = {"HEIF"}

# What the model is sent: the long side at most this many pixels, as JPEG.
MODEL_IMAGE_MAX_SIDE = 1568
MODEL_IMAGE_QUALITY = 85


@dataclass
class StoredImage:
    data: bytes
    content_type: str
    suffix: str
    width: int
    height: int


def unsupported() -> ApiError:
    return ApiError(415, "unsupported_file_type", "Only JPEG, PNG, WebP and HEIC photos are accepted")


def too_large() -> ApiError:
    return ApiError(413, "file_too_large", f"A photo may be at most {limits.PHOTO_MAX_BYTES // (1024 * 1024)} MB")


def prepare(data: bytes) -> StoredImage:
    """Checks the file by its content and returns what to store."""
    if len(data) > limits.PHOTO_MAX_BYTES:
        raise too_large()
    try:
        with Image.open(BytesIO(data)) as image:
            kind = image.format or ""
            if kind not in _KEPT and kind not in _CONVERTED:
                raise unsupported()
            image.load()
            width, height = image.size
            if kind in _KEPT:
                content_type, suffix = _KEPT[kind]
                return StoredImage(data, content_type, suffix, width, height)
            out = BytesIO()
            image.convert("RGB").save(out, "JPEG", quality=90)
            return StoredImage(out.getvalue(), "image/jpeg", ".jpg", width, height)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise unsupported() from None


def for_model(data: bytes) -> str:
    """A photo as the model gets it: upright, scaled down, JPEG, base64."""
    with Image.open(BytesIO(data)) as image:
        upright = ImageOps.exif_transpose(image).convert("RGB")
        upright.thumbnail((MODEL_IMAGE_MAX_SIDE, MODEL_IMAGE_MAX_SIDE))
        out = BytesIO()
        upright.save(out, "JPEG", quality=MODEL_IMAGE_QUALITY)
    return base64.b64encode(out.getvalue()).decode("ascii")


async def add_photo(db: AsyncSession, storage: Storage, project: Project, data: bytes) -> Photo:
    """`project` must be locked (SELECT … FOR UPDATE), so the per-project limit holds."""
    image = prepare(data)
    count = await db.scalar(select(func.count()).select_from(Photo).where(Photo.project_id == project.id))
    if (count or 0) >= limits.PHOTOS_PER_PROJECT:
        raise ApiError(409, "photo_limit_reached", f"A project holds at most {limits.PHOTOS_PER_PROJECT} photos")
    key = await storage.save(image.data, image.suffix)
    photo = Photo(project_id=project.id, storage_key=key, content_type=image.content_type, width=image.width,
                  height=image.height, created_at=utcnow())
    db.add(photo)
    project.updated_at = utcnow()
    await db.flush()
    return photo


async def get_photo(db: AsyncSession, photo_id: uuid.UUID) -> Photo | None:
    return await db.get(Photo, photo_id)


async def photos_of_project(db: AsyncSession, project_id: uuid.UUID, ids: list[uuid.UUID]) -> dict[uuid.UUID, Photo]:
    if not ids:
        return {}
    rows = await db.scalars(select(Photo).where(Photo.project_id == project_id, Photo.id.in_(ids)))
    return {p.id: p for p in rows}
