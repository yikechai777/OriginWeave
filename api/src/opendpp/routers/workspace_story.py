import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.auth import product_writer
from opendpp.db import get_session
from opendpp.models import DPPRecord, Product
from opendpp.models.attachment import RecordAttachment
from opendpp.models.claims import GTINClaim
from opendpp.models.operations import User
from opendpp.passport_story import linked_claims
from opendpp.passport_visibility import public_record_available, public_record_conditions
from opendpp.routers.dpp import identity_history, same_identity, workspace_item
from opendpp.schemas.dpp import ProductRead
from opendpp.validation import validate_dpp_data

router = APIRouter(prefix="/api", tags=["workspace"])


def scoped_records(user):
    query = select(DPPRecord, Product).join(Product, DPPRecord.product_id == Product.id)
    if user.role == "member":
        query = query.where(or_(and_(DPPRecord.status.in_(("draft", "discarded")), DPPRecord.private_owner_id == user.id), and_(DPPRecord.status.not_in(("draft", "discarded")), Product.owner_id == user.id)))
    return query


@router.get("/products/{product_id}/batches")
async def product_batches(product_id: uuid.UUID, response: Response, user: User = Depends(product_writer), session: AsyncSession = Depends(get_session), limit: int = Query(12, ge=1, le=50), offset: int = Query(0, ge=0)):
    response.headers["Cache-Control"] = "private, no-store"
    product = await session.get(Product, product_id)
    if product is None or (user.role == "member" and product.owner_id != user.id):
        raise HTTPException(404, "Product not found")
    # Pick a current version per exact product/lot/serial identity, preferring an
    # active release or draft over a later discarded attempt.
    ranked = scoped_records(user).where(Product.id == product_id).with_only_columns(DPPRecord.id.label("id"), func.row_number().over(partition_by=(DPPRecord.lot, DPPRecord.serial), order_by=(case((DPPRecord.status == "discarded", 1), else_=0), DPPRecord.version.desc())).label("position")).subquery()
    query = select(DPPRecord).where(DPPRecord.id.in_(select(ranked.c.id).where(ranked.c.position == 1)))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    records = list(await session.scalars(query.order_by(DPPRecord.updated_at.desc(), DPPRecord.id).offset(offset).limit(limit)))
    related = await identity_history(session, records)
    return {"items": [workspace_item(record, product, related) for record in records], "total": total, "limit": limit, "offset": offset}


@router.get("/workspace/tasks")
async def workspace_tasks(response: Response, user: User = Depends(product_writer), session: AsyncSession = Depends(get_session)):
    response.headers["Cache-Control"] = "private, no-store"
    window = 100
    products = select(Product).where(Product.ownership_verified.is_(False))
    if user.role == "member":
        products = products.where(Product.owner_id == user.id)
    review_total = await session.scalar(select(func.count()).select_from(products.subquery()))
    review_rows = list(await session.scalars(products.order_by(Product.created_at.desc(), Product.id).limit(12)))
    pending = set(await session.scalars(select(GTINClaim.gtin).join(Product, Product.gtin == GTINClaim.gtin).where(Product.id.in_([item.id for item in review_rows]), GTINClaim.requestor_id == Product.owner_id, GTINClaim.status == "pending")))
    drafts = scoped_records(user).where(DPPRecord.status == "draft")
    draft_total = await session.scalar(select(func.count()).select_from(drafts.subquery()))
    draft_rows = (await session.execute(drafts.order_by(DPPRecord.updated_at.desc(), DPPRecord.id).limit(window))).all()
    current = scoped_records(user).where(*public_record_conditions())
    current_total = await session.scalar(select(func.count()).select_from(current.subquery()))
    current_rows = (await session.execute(current.order_by(DPPRecord.published_at.desc(), DPPRecord.id).limit(window))).all()
    files = list(await session.scalars(select(RecordAttachment).where(RecordAttachment.record_id.in_([record.id for record, _ in draft_rows]), RecordAttachment.deleted_at.is_(None))))
    tasks = []
    missing = 0
    for record, product in draft_rows:
        errors = validate_dpp_data(record.schema_version, record.data)
        documents = [item for item in files if item.record_id == record.id]
        links_need_review = any(link["status"] != "current" for item in documents for link in linked_claims(item, record))
        has_image = any(item.kind == "product_image" and item.visibility == "public" for item in documents)
        if errors:
            missing += 1
        tasks.append({"record_id": str(record.id), "product": ProductRead.model_validate(product).model_dump(mode="json"), "lot": record.lot, "serial": record.serial, "kind": "missing_information" if errors else "review_evidence" if links_need_review else "ready_to_preview", "issue_count": len(errors), "needs_public_image": not has_image, "needs_ownership_review": not product.ownership_verified})
    ready = [item for item in tasks if item["kind"] == "ready_to_preview"]
    today = datetime.now(UTC).date()
    upcoming = []
    for record, product in current_rows:
        for certificate in record.data.get("compliance", {}).get("certifications", []):
            expiry = certificate.get("validUntil")
            if not expiry:
                continue
            try:
                expiry_date = date.fromisoformat(expiry)
            except (ValueError, TypeError):
                continue
            if expiry_date <= today + timedelta(days=30):
                upcoming.append({"record_id": str(record.id), "product": ProductRead.model_validate(product).model_dump(mode="json"), "lot": record.lot, "serial": record.serial, "scheme": certificate["scheme"], "identifier": certificate["identifier"], "valid_until": expiry, "expired": expiry_date < today})
    upcoming.sort(key=lambda item: (item["valid_until"], item["record_id"], item["identifier"]))
    return {"ownership": {"total": review_total, "items": [{"product": ProductRead.model_validate(item).model_dump(mode="json"), "review_pending": item.gtin in pending} for item in review_rows]}, "drafts": {"total": draft_total, "checked": len(draft_rows), "missing_information": missing, "ready_to_publish": len(ready), "items": tasks[:12], "ready_items": ready[:12], "incomplete_items": [item for item in tasks if item["kind"] == "missing_information"][:12]}, "certifications": {"total_passports": current_total, "checked_passports": len(current_rows), "total_reminders": len(upcoming), "items": upcoming[:20]}, "window_limit": window}


@router.get("/dpp/{record_id}/releases")
async def public_releases(record_id: uuid.UUID, response: Response, session: AsyncSession = Depends(get_session), limit: int = Query(10, ge=1, le=25), offset: int = Query(0, ge=0)):
    response.headers["Cache-Control"] = "no-store"
    record = await session.get(DPPRecord, record_id)
    if not await public_record_available(session, record):
        raise HTTPException(404, "Passport not found")
    query = select(DPPRecord).where(*same_identity(record), DPPRecord.status.in_(("published", "withdrawn")))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    records = await session.scalars(query.order_by(DPPRecord.version.desc()).offset(offset).limit(limit))
    return {"items": [{"version": row.version, "status": row.status, "published_at": row.published_at, "change_summary": row.change_summary if row.status == "published" else None} for row in records], "total": total, "limit": limit, "offset": offset}
