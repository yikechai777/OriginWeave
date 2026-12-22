"""Bounded version evidence storage. Private files never use a public static mount."""
import hashlib
import io
import re
import uuid
import warnings
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic_settings import BaseSettings
from sqlalchemy import select

from opendpp.models.attachment import RecordAttachment


class AttachmentSettings(BaseSettings):
    attachment_dir: Path = Path("/data/attachments")
    attachment_max_file_bytes: int = 5 * 1024 * 1024
    attachment_max_record_files: int = 10
    attachment_max_owner_bytes: int = 50 * 1024 * 1024
    attachment_max_total_bytes: int = 1024 * 1024 * 1024
    attachment_max_total_files: int = 5000


def store_root():
    root = AttachmentSettings().attachment_dir.resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def file_path(storage_name):
    if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp|pdf)", storage_name):
        raise HTTPException(503, "Stored file is unavailable")
    return store_root() / storage_name


def normalize_file(raw: bytes, kind: str):
    if raw.startswith(b"%PDF-"):
        if kind == "product_image":
            raise HTTPException(422, "Product images must be PNG, JPEG or WebP")
        if len(raw) < 12 or b"%%EOF" not in raw[-2048:]:
            raise HTTPException(422, "The PDF file is incomplete")
        return raw, "application/pdf", ".pdf"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in {"PNG", "JPEG", "WEBP"}:
                    raise ValueError("unsupported image")
                if image.width * image.height > 20_000_000:
                    raise ValueError("image too large")
                image.verify()
            with Image.open(io.BytesIO(raw)) as image:
                image = ImageOps.exif_transpose(image)
                image.thumbnail((2400, 2400))
                rgba = image.convert("RGBA")
                clean = Image.new("RGBA", rgba.size)
                clean.paste(rgba)
                output = io.BytesIO()
                clean.save(output, format="WEBP", quality=88, method=4)
                normalized = output.getvalue()
        if len(normalized) > AttachmentSettings().attachment_max_file_bytes:
            raise ValueError("normalized image too large")
        return normalized, "image/webp", ".webp"
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise HTTPException(422, "Upload a valid PNG, JPEG, WebP or PDF file; images must be at most 20 megapixels") from exc


def attachment_out(row, record=None):
    from opendpp.passport_story import linked_claims

    return {
        "id": row.id, "record_id": row.record_id, "kind": row.kind,
        "visibility": row.visibility, "name": row.original_name,
        "content_type": row.content_type, "byte_size": row.byte_size,
        "sha256": row.sha256, "created_at": row.created_at,
        "source_attachment_id": row.source_attachment_id,
        "is_cover": row.is_cover,
        "claim_links": linked_claims(row, record),
    }


async def clone_attachments(session, source, target, user):
    """Copy immutable metadata, sharing a verified blob across versions."""
    rows = await session.scalars(select(RecordAttachment).where(
        RecordAttachment.record_id == source.id, RecordAttachment.deleted_at.is_(None)
    ))
    for row in rows:
        if row.visibility == "private" and row.uploader_id != user.id:
            continue
        session.add(RecordAttachment(
            id=uuid.uuid4(), record_id=target.id, uploader_id=row.uploader_id,
            source_attachment_id=row.id, kind=row.kind, visibility=row.visibility,
            is_cover=row.is_cover, claim_links=dict(row.claim_links or {}),
            original_name=row.original_name, content_type=row.content_type,
            byte_size=row.byte_size, sha256=row.sha256, storage_name=row.storage_name,
        ))


def verify_blob(row):
    try:
        raw = file_path(row.storage_name).read_bytes()
    except OSError as exc:
        raise HTTPException(503, "Stored file is unavailable") from exc
    if len(raw) != row.byte_size or hashlib.sha256(raw).hexdigest() != row.sha256:
        raise HTTPException(503, "Stored file could not be verified")
    return raw
