import asyncio
import hashlib
import uuid
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ConfigDict, Field
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.attachments import (
    AttachmentSettings,
    attachment_out,
    file_path,
    normalize_file,
    store_root,
    verify_blob,
)
from opendpp.auth import audit, current_user, product_writer
from opendpp.db import get_session
from opendpp.models import DPPRecord, Product
from opendpp.models.attachment import RecordAttachment
from opendpp.models.operations import User
from opendpp.passport_story import claim_targets, value_hash
from opendpp.passport_visibility import public_record_available
from opendpp.routers.dpp import owned_record, require_revision
from opendpp.schemas.dpp import DraftControl

router = APIRouter(prefix="/api", tags=["attachments"])
upload_slots = asyncio.Semaphore(2)


async def viewer(request, session):
    try:
        return await current_user(request, session)
    except HTTPException:
        return None


def private_access(row, user):
    return user is not None and (user.role == "admin" or row.uploader_id == user.id)


async def visible_attachment(session, row, user):
    if not row or row.deleted_at is not None:
        return False
    if private_access(row, user):
        return True
    record = await session.get(DPPRecord, row.record_id)
    if row.visibility == "public" and await public_record_available(session, record):
        return True
    if user:
        product = await session.get(Product, record.product_id)
        private_record = record.status in ("draft", "discarded")
        owner_id = record.private_owner_id if private_record else product.owner_id
        return row.visibility == "public" and (user.role in ("admin", "operator") or owner_id == user.id)
    return False


@router.get("/dpp/{record_id}/attachments")
async def list_attachments(record_id: uuid.UUID, request: Request, response: Response, session: AsyncSession = Depends(get_session)):
    response.headers["Cache-Control"] = "private, no-store"
    record = await session.get(DPPRecord, record_id)
    if record is None:
        raise HTTPException(404, "Passport not found")
    user = await viewer(request, session)
    product = await session.get(Product, record.product_id)
    owner_id = record.private_owner_id if record.status in ("draft", "discarded") else product.owner_id
    may_read = user is not None and (user.role in ("admin", "operator") or owner_id == user.id)
    if not may_read and not await public_record_available(session, record):
        raise HTTPException(404, "Passport not found")
    rows = await session.scalars(select(RecordAttachment).where(RecordAttachment.record_id == record.id, RecordAttachment.deleted_at.is_(None)).order_by(RecordAttachment.created_at, RecordAttachment.id))
    result = []
    for row in rows:
        if await visible_attachment(session, row, user):
            result.append(attachment_out(row, record))
    return {"items": result, "edit_revision": record.edit_revision, "claim_targets": [{"path": item["path"], "label": item["label"]} for item in claim_targets(record.data)]}


@router.post("/dpp/{record_id}/attachments", status_code=201)
async def upload_attachment(
    record_id: uuid.UUID, request: Request,
    expected_revision: int = Query(ge=1),
    kind: Literal["product_image", "report", "certificate"] = "product_image",
    visibility: Literal["private", "public"] = "private",
    x_filename: str = Header(max_length=2048),
    user: User = Depends(product_writer), session: AsyncSession = Depends(get_session),
):
    limits = AttachmentSettings()
    try:
        name = unquote(x_filename, encoding="utf-8", errors="strict").replace("\\", "/").rsplit("/", 1)[-1]
    except UnicodeError as exc:
        raise HTTPException(422, "Invalid file name") from exc
    if not name or len(name) > 255 or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise HTTPException(422, "Use a file name of 1 to 255 characters without control characters")
    try:
        if int(request.headers.get("content-length", "0")) > limits.attachment_max_file_bytes:
            raise HTTPException(413, "Files must be at most 5 MB")
    except ValueError as exc:
        raise HTTPException(400, "Invalid content length") from exc
    if upload_slots.locked():
        raise HTTPException(429, "Other uploads are in progress. Try again shortly")
    async with upload_slots:
        raw = bytearray()
        try:
            async with asyncio.timeout(15):
                async for chunk in request.stream():
                    raw.extend(chunk)
                    if len(raw) > limits.attachment_max_file_bytes:
                        raise HTTPException(413, "Files must be at most 5 MB")
        except TimeoutError as exc:
            raise HTTPException(408, "Upload timed out") from exc
        normalized, content_type, suffix = await run_in_threadpool(normalize_file, bytes(raw), kind)
        if content_type.startswith("image/"):
            name = (name.rsplit(".", 1)[0] or "product-image") + suffix
        record, product = await owned_record(session, user, record_id)
        require_revision(record, expected_revision)
        if record.status != "draft":
            raise HTTPException(409, "Attachments can only change on an active draft")
        if session.bind.dialect.name == "postgresql":
            await session.execute(text("SELECT pg_advisory_xact_lock(1282026)"))
        files = await session.scalar(select(func.count()).select_from(RecordAttachment).where(RecordAttachment.record_id == record.id, RecordAttachment.deleted_at.is_(None)))
        if files >= limits.attachment_max_record_files:
            raise HTTPException(422, "A version can contain at most 10 attachments")
        active = select(RecordAttachment.storage_name, func.max(RecordAttachment.byte_size).label("size")).where(RecordAttachment.deleted_at.is_(None)).group_by(RecordAttachment.storage_name)
        total = await session.scalar(select(func.coalesce(func.sum(active.subquery().c.size), 0)))
        owned = active.join(DPPRecord, RecordAttachment.record_id == DPPRecord.id).join(Product, DPPRecord.product_id == Product.id).where(Product.owner_id == product.owner_id)
        used = await session.scalar(select(func.coalesce(func.sum(owned.subquery().c.size), 0)))
        stored_files = [path for path in store_root().iterdir() if path.is_file()]
        disk_bytes = sum(path.stat().st_size for path in stored_files)
        if disk_bytes + len(normalized) > limits.attachment_max_total_bytes or len(stored_files) >= limits.attachment_max_total_files:
            raise HTTPException(413, "Attachment storage quota reached")
        if total + len(normalized) > limits.attachment_max_total_bytes or used + len(normalized) > limits.attachment_max_owner_bytes:
            raise HTTPException(413, "Attachment storage quota reached")
        storage_name = uuid.uuid4().hex + suffix
        target = file_path(storage_name)
        try:
            with target.open("xb") as output:
                output.write(normalized)
            target.chmod(0o600)
            row = RecordAttachment(record_id=record.id, uploader_id=user.id, kind=kind, visibility=visibility, original_name=name, content_type=content_type, byte_size=len(normalized), sha256=hashlib.sha256(normalized).hexdigest(), storage_name=storage_name)
            session.add(row)
            record.edit_revision += 1
            await session.flush()
            audit(session, user, "attachment_added", str(row.id), {"record_id": str(record.id), "sha256": row.sha256, "visibility": visibility})
            await session.commit()
            await session.refresh(row)
        except BaseException:
            # A commit failure can have an unknown outcome. Retain the blob so a
            # committed attachment never points at a deleted file; backup includes it.
            raise
    return {"attachment": attachment_out(row, record), "edit_revision": record.edit_revision}


class AttachmentMetadata(DraftControl):
    model_config = ConfigDict(extra="forbid")
    visibility: Literal["private", "public"] | None = None
    is_cover: bool | None = None
    claim_paths: list[str] | None = Field(default=None, max_length=10)


@router.put("/attachments/{attachment_id}/metadata")
async def update_attachment_metadata(attachment_id: uuid.UUID, payload: AttachmentMetadata, user: User = Depends(product_writer), session: AsyncSession = Depends(get_session)):
    row = await session.get(RecordAttachment, attachment_id)
    if not row or row.deleted_at is not None:
        raise HTTPException(404, "File not found")
    record, _product = await owned_record(session, user, row.record_id)
    require_revision(record, payload.expected_revision)
    await session.refresh(row)
    if record.status != "draft" or row.deleted_at is not None or not (private_access(row, user) or row.visibility == "public"):
        raise HTTPException(409, "Only accessible draft attachments can be changed")
    if payload.visibility is not None and payload.visibility != row.visibility:
        if not private_access(row, user):
            raise HTTPException(403, "Only the uploader or an administrator can change file visibility")
        row.visibility = payload.visibility
    if payload.claim_paths is not None:
        targets = {item["path"]: item for item in claim_targets(record.data)}
        if len(set(payload.claim_paths)) != len(payload.claim_paths) or any(path not in targets for path in payload.claim_paths):
            raise HTTPException(422, "Choose declarations from the current saved passport")
        if row.kind == "product_image" and payload.claim_paths:
            raise HTTPException(422, "Link a report or certificate to a declaration")
        row.claim_links = {path: value_hash(targets[path]["value"]) for path in payload.claim_paths}
    if payload.is_cover:
        if row.kind != "product_image" or row.visibility != "public":
            raise HTTPException(422, "The cover must be a public product image")
        await session.execute(update(RecordAttachment).where(RecordAttachment.record_id == record.id).values(is_cover=False))
        row.is_cover = True
    elif payload.is_cover is False or row.visibility != "public":
        row.is_cover = False
    record.edit_revision += 1
    audit(session, user, "attachment_metadata_updated", str(row.id), {"record_id": str(record.id)})
    await session.commit()
    return {"attachment": attachment_out(row, record), "edit_revision": record.edit_revision}


@router.get("/attachments/{attachment_id}/file")
async def download_attachment(attachment_id: uuid.UUID, request: Request, download: bool = False, session: AsyncSession = Depends(get_session)):
    row = await session.get(RecordAttachment, attachment_id)
    if not await visible_attachment(session, row, await viewer(request, session)):
        raise HTTPException(404, "File not found")
    raw = await run_in_threadpool(verify_blob, row)
    disposition = "attachment" if download or row.content_type == "application/pdf" else "inline"
    return Response(raw, media_type=row.content_type, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox", "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(row.original_name, safe='')}"})


@router.delete("/attachments/{attachment_id}")
async def remove_attachment(attachment_id: uuid.UUID, payload: DraftControl, user: User = Depends(product_writer), session: AsyncSession = Depends(get_session)):
    row = await session.get(RecordAttachment, attachment_id)
    if not row or row.deleted_at is not None:
        raise HTTPException(404, "File not found")
    record, _product = await owned_record(session, user, row.record_id)
    require_revision(record, payload.expected_revision)
    if record.status != "draft" or not (private_access(row, user) or row.visibility == "public"):
        raise HTTPException(409, "Only accessible draft attachments can be removed")
    row.deleted_at = datetime.now(UTC)
    record.edit_revision += 1
    audit(session, user, "attachment_removed", str(row.id), {"record_id": str(record.id)})
    await session.flush()
    remaining = await session.scalar(select(func.count()).select_from(RecordAttachment).where(RecordAttachment.storage_name == row.storage_name, RecordAttachment.deleted_at.is_(None)))
    await session.commit()
    if not remaining:
        file_path(row.storage_name).unlink(missing_ok=True)
    return {"ok": True, "edit_revision": record.edit_revision}
