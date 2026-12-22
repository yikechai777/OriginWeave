import uuid
from copy import deepcopy
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.auth import audit, current_user, product_writer
from opendpp.claims_service import apply_registration_claim, require_publish_ownership
from opendpp.db import get_session
from opendpp.models import DPPRecord, Product
from opendpp.models.attachment import RecordAttachment
from opendpp.models.operations import User
from opendpp.passport_visibility import latest_release, public_record_conditions, withdrawal_notice
from opendpp.schemas import DPPRecordCreate, DPPRecordRead, ProductCreate, ProductRead
from opendpp.schemas.dpp import DraftControl, DraftUpdate, WithdrawRequest
from opendpp.validation import validate_dpp_data

router = APIRouter(prefix="/api", tags=["dpp"])


@router.post("/products", response_model=ProductRead, status_code=201)
async def create_product(
    payload: ProductCreate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(product_writer),
):
    product = Product(**payload.model_dump(), owner_id=user.id)
    await apply_registration_claim(session, user, product)
    session.add(product)
    try:
        await session.flush()
        audit(session, user, "product_created", str(product.id))
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, "GTIN already exists") from exc
    await session.refresh(product)
    return product


@router.get("/products", response_model=list[ProductRead])
async def list_products(
    response: Response,
    session: AsyncSession = Depends(get_session),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    gtin: str | None = None,
):
    query = select(Product).where(
        Product.id.in_(select(DPPRecord.product_id).where(*public_record_conditions()))
    )
    if gtin:
        query = query.where(Product.gtin == gtin)
    response.headers["X-Total-Count"] = str(
        await session.scalar(select(func.count()).select_from(query.subquery()))
    )
    return list(
        await session.scalars(query.order_by(Product.name, Product.id).offset(offset).limit(limit))
    )


@router.get("/products/mine", response_model=list[ProductRead])
async def own_products(
    response: Response,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    gtin: str | None = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    query = select(Product)
    if user.role == "member":
        query = query.where(Product.owner_id == user.id)
    if gtin:
        query = query.where(Product.gtin == gtin)
    response.headers["X-Total-Count"] = str(
        await session.scalar(select(func.count()).select_from(query.subquery()))
    )
    return list(
        await session.scalars(query.order_by(Product.name, Product.id).offset(offset).limit(limit))
    )


async def readable_product(session, product, request):
    if product is None:
        raise HTTPException(404, "product not found")
    published = await session.scalar(
        select(DPPRecord.id)
        .where(DPPRecord.product_id == product.id, *public_record_conditions())
        .limit(1)
    )
    if not published:
        try:
            user = await current_user(request, session)
        except HTTPException:
            raise HTTPException(404, "product not found") from None
        if user.role not in ("admin", "operator") and product.owner_id != user.id:
            raise HTTPException(404, "product not found")
    return product


@router.get("/products/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: uuid.UUID,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await readable_product(session, await session.get(Product, product_id), request)


def validate_record(payload, product, *, publishing):
    if publishing:
        errors = validate_dpp_data(payload.schema_version, payload.data)
        if errors:
            raise HTTPException(
                422,
                {
                    "message": "DPP data failed schema validation",
                    "errors": [{"path": list(e.absolute_path), "error": e.message} for e in errors],
                },
            )
    identity = payload.data.get("identification", {})
    manufacturing = payload.data.get("manufacturing", {})
    if not isinstance(identity, dict) or not isinstance(manufacturing, dict):
        raise HTTPException(422, "Identification and manufacturing must be objects")
    if "gtin" in identity and identity["gtin"] != product.gtin:
        raise HTTPException(422, "Passport GTIN must match the product GTIN")
    for key in ("lot", "serial"):
        value = getattr(payload, key)
        if (publishing or key in identity) and identity.get(key) != value:
            raise HTTPException(422, "Passport lot and serial must match the record identifiers")
    if payload.serial is not None and payload.lot is None:
        raise HTTPException(422, "A serial number requires a batch or lot")
    if "batchNumber" in manufacturing and manufacturing["batchNumber"] != payload.lot:
        raise HTTPException(422, "Manufacturing batchNumber must match lot")


def same_identity(record):
    return (
        DPPRecord.product_id == record.product_id,
        DPPRecord.lot.is_not_distinct_from(record.lot),
        DPPRecord.serial.is_not_distinct_from(record.serial),
    )


async def owned_record(session, user, record_id):
    record = await session.get(DPPRecord, record_id)
    if record is None:
        raise HTTPException(404, "DPP record not found")
    product = await session.get(Product, record.product_id, with_for_update=True)
    if user.role == "member" and (
        (record.private_owner_id != user.id)
        if record.status in ("draft", "discarded")
        else (product.owner_id != user.id)
    ):
        raise HTTPException(403, "You can only manage your own passports")
    # Refresh after acquiring the per-product lifecycle lock.
    await session.refresh(record)
    return record, product


@router.post("/dpp", response_model=DPPRecordRead, status_code=201)
async def create_dpp(
    payload: DPPRecordCreate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(product_writer),
):
    product = await session.get(Product, payload.product_id, with_for_update=True)
    if product is None:
        raise HTTPException(404, "product not found")
    if user.role == "member" and product.owner_id != user.id:
        raise HTTPException(403, "You can only add passports to your own products")
    if payload.status == "published":
        await require_publish_ownership(session, user, product)
    validate_record(payload, product, publishing=payload.status == "published")
    history = list(
        await session.scalars(
            select(DPPRecord)
            .where(
                DPPRecord.product_id == product.id,
                DPPRecord.lot == payload.lot,
                DPPRecord.serial == payload.serial,
            )
            .order_by(DPPRecord.version.desc())
        )
    )
    if any(record.status != "discarded" for record in history):
        raise HTTPException(409, "a DPP record for this (product, lot, serial) already exists")
    record = DPPRecord(
        product_id=payload.product_id,
        lot=payload.lot,
        serial=payload.serial,
        schema_version=payload.schema_version,
        data=payload.data,
        status=payload.status,
        private_owner_id=product.owner_id if payload.status == "draft" else None,
        version=history[0].version + 1 if history else 1,
        previous_record_id=history[0].id if history else None,
        published_at=datetime.now(UTC) if payload.status == "published" else None,
        change_summary=payload.change_summary.strip() or None if payload.change_summary else None,
    )
    session.add(record)
    try:
        await session.flush()
        audit(session, user, "passport_created", str(record.id))
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, "a DPP record for this (product, lot, serial) already exists"
        ) from exc
    await session.refresh(record)
    return record


@router.get("/workspace/passports")
async def workspace_passports(
    response: Response,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    gtin: str | None = None,
    lot: str | None = None,
    status: Literal["draft", "published", "discarded", "withdrawn"] | None = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    query = select(DPPRecord, Product).join(Product, DPPRecord.product_id == Product.id)
    if user.role == "member":
        query = query.where(
            or_(
                and_(
                    DPPRecord.status.in_(("draft", "discarded")),
                    DPPRecord.private_owner_id == user.id,
                ),
                and_(DPPRecord.status.not_in(("draft", "discarded")), Product.owner_id == user.id),
            )
        )
    if gtin:
        query = query.where(Product.gtin == gtin)
    if lot:
        query = query.where(DPPRecord.lot == lot)
    if status:
        query = query.where(DPPRecord.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (
        await session.execute(
            query.order_by(DPPRecord.updated_at.desc(), DPPRecord.id).offset(offset).limit(limit)
        )
    ).all()
    records = [record for record, _product in rows]
    related = await identity_history(session, records)
    items = [workspace_item(record, product, related) for record, product in rows]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


async def identity_history(session, records):
    if not records:
        return []
    # Only small metadata for identities on this page; avoid loading historical passport data.
    query = select(
        DPPRecord.id,
        DPPRecord.product_id,
        DPPRecord.lot,
        DPPRecord.serial,
        DPPRecord.status,
        DPPRecord.version,
    ).where(or_(*(and_(*same_identity(record)) for record in records)))
    return (await session.execute(query)).all()


def workspace_item(record, product, related):
    siblings = [
        row
        for row in related
        if (row.product_id, row.lot, row.serial) == (record.product_id, record.lot, record.serial)
    ]
    published = [row for row in siblings if row.status in ("published", "withdrawn")]
    latest = max(published, key=lambda row: row.version, default=None)
    is_latest = latest is not None and latest.id == record.id
    can_revise = is_latest and not any(row.status == "draft" for row in siblings)
    return {
        **DPPRecordRead.model_validate(record).model_dump(mode="json"),
        "product": ProductRead.model_validate(product).model_dump(mode="json"),
        "is_latest_published": is_latest and record.status == "published",
        "has_public_passport": latest is not None and latest.status == "published",
        "can_revise": can_revise,
        "can_withdraw": is_latest and record.status == "published",
        "can_edit": record.status == "draft",
        "can_discard": record.status == "draft",
    }


def require_revision(record, expected_revision):
    if record.edit_revision != expected_revision:
        raise HTTPException(
            409,
            "This draft changed in another session. Reload the latest version before continuing",
        )


@router.get("/dpp/{record_id}/history")
async def passport_history(
    record_id: uuid.UUID,
    response: Response,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    response.headers["Cache-Control"] = "private, no-store"
    record, product = await owned_record(session, user, record_id)
    query = select(DPPRecord).where(*same_identity(record))
    if user.role == "member":
        query = query.where(
            or_(
                DPPRecord.status.not_in(("draft", "discarded")),
                DPPRecord.private_owner_id == user.id,
            )
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    records = list(
        await session.scalars(query.order_by(DPPRecord.version.desc()).offset(offset).limit(limit))
    )
    related = await identity_history(session, [record])
    return {
        "items": [workspace_item(row, product, related) for row in records],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.put("/dpp/{record_id}", response_model=DPPRecordRead)
async def update_draft(
    record_id: uuid.UUID,
    payload: DraftUpdate,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
):
    record, product = await owned_record(session, user, record_id)
    require_revision(record, payload.expected_revision)
    if record.status != "draft":
        raise HTTPException(
            409, "Only active drafts can be edited. Published and discarded versions are immutable"
        )
    if (payload.product_id, payload.lot, payload.serial) != (
        record.product_id,
        record.lot,
        record.serial,
    ):
        raise HTTPException(422, "Draft product, lot and serial cannot change")
    if payload.status != "draft":
        raise HTTPException(422, "Use the publish endpoint to publish a draft")
    validate_record(payload, product, publishing=False)
    record.data = payload.data
    record.schema_version = payload.schema_version
    record.change_summary = payload.change_summary.strip() or None if payload.change_summary else None
    record.edit_revision += 1
    audit(session, user, "draft_updated", str(record.id), {"edit_revision": record.edit_revision})
    await session.commit()
    await session.refresh(record)
    return record


@router.post("/dpp/{record_id}/publish", response_model=DPPRecordRead)
async def publish_draft(
    record_id: uuid.UUID,
    payload: DraftControl,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
):
    record, product = await owned_record(session, user, record_id)
    require_revision(record, payload.expected_revision)
    if record.status != "draft":
        raise HTTPException(409, "Only active drafts can be published")
    await require_publish_ownership(session, user, product)
    validate_record(
        DPPRecordCreate(
            product_id=record.product_id,
            lot=record.lot,
            serial=record.serial,
            schema_version=record.schema_version,
            data=record.data,
        ),
        product,
        publishing=True,
    )
    from opendpp.models.attachment import RecordAttachment
    from opendpp.passport_story import linked_claims

    documents = await session.scalars(select(RecordAttachment).where(RecordAttachment.record_id == record.id, RecordAttachment.deleted_at.is_(None)))
    if any(link["status"] != "current" for document in documents for link in linked_claims(document, record)):
        raise HTTPException(422, "A declaration changed after linking supporting documents. Review or remove its evidence links before publishing")
    record.status = "published"
    record.edit_revision += 1
    record.published_at = datetime.now(UTC)
    audit(session, user, "passport_published", str(record.id), {"version": record.version})
    await session.commit()
    await session.refresh(record)
    return record


@router.post("/dpp/{record_id}/withdraw", response_model=DPPRecordRead)
async def withdraw_passport(
    record_id: uuid.UUID,
    payload: WithdrawRequest,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
):
    record, _product = await owned_record(session, user, record_id)
    require_revision(record, payload.expected_revision)
    latest = await latest_release(session, record)
    if record.status != "published" or latest.id != record.id:
        raise HTTPException(409, "Only the current published version can be withdrawn")
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(422, "Enter a withdrawal reason")
    record.status = "withdrawn"
    record.withdrawal_reason = reason
    record.withdrawn_at = datetime.now(UTC)
    record.withdrawn_by = user.id
    record.edit_revision += 1
    audit(
        session,
        user,
        "passport_withdrawn",
        str(record.id),
        {"reason": reason, "version": record.version},
    )
    await session.commit()
    await session.refresh(record)
    return record


@router.get("/dpp/{record_id}/public-status")
async def public_status(
    record_id: uuid.UUID, response: Response, session: AsyncSession = Depends(get_session)
):
    response.headers["Cache-Control"] = "no-store"
    record = await session.get(DPPRecord, record_id)
    if record is None or record.status not in ("published", "withdrawn"):
        raise HTTPException(404, "DPP record not found")
    latest = await latest_release(session, record)
    if record.status == "withdrawn" or latest.status == "withdrawn":
        return withdrawal_notice(record, record if record.status == "withdrawn" else latest)
    return {"id": str(record.id), "status": record.status, "version": record.version}


@router.post("/dpp/{record_id}/discard", response_model=DPPRecordRead)
async def discard_draft(
    record_id: uuid.UUID,
    payload: DraftControl,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
):
    record, _product = await owned_record(session, user, record_id)
    require_revision(record, payload.expected_revision)
    if record.status != "draft":
        raise HTTPException(409, "Only active drafts can be discarded")
    record.status = "discarded"
    record.edit_revision += 1
    audit(
        session,
        user,
        "draft_discarded",
        str(record.id),
        {"version": record.version, "edit_revision": record.edit_revision},
    )
    await session.commit()
    await session.refresh(record)
    return record


@router.post("/dpp/{record_id}/revisions", response_model=DPPRecordRead, status_code=201)
async def revise_passport(
    record_id: uuid.UUID,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
):
    record, product = await owned_record(session, user, record_id)
    if record.status not in ("published", "withdrawn"):
        raise HTTPException(409, "Only released passports can be revised")
    history = list(
        await session.scalars(
            select(DPPRecord).where(*same_identity(record)).order_by(DPPRecord.version.desc())
        )
    )
    latest_published = next(
        (row for row in history if row.status in ("published", "withdrawn")), None
    )
    if latest_published.id != record.id or any(row.status == "draft" for row in history):
        raise HTTPException(
            409, "Use the latest published version; an active draft may already exist"
        )
    revision = DPPRecord(
        product_id=record.product_id,
        lot=record.lot,
        serial=record.serial,
        schema_version=record.schema_version,
        data=deepcopy(record.data),
        status="draft",
        private_owner_id=product.owner_id,
        version=history[0].version + 1,
        previous_record_id=record.id,
    )
    session.add(revision)
    await session.flush()
    from opendpp.attachments import clone_attachments

    await clone_attachments(session, record, revision, user)
    audit(
        session,
        user,
        "passport_revision_created",
        str(revision.id),
        {"previous_record_id": str(record.id)},
    )
    await session.commit()
    await session.refresh(revision)
    return revision


@router.get("/dpp/{record_id}", response_model=None)
async def get_dpp(
    record_id: uuid.UUID,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    response.headers["Cache-Control"] = "private, no-store"
    record = await session.get(DPPRecord, record_id)
    if record is None:
        raise HTTPException(404, "DPP record not found")
    if record.status in ("published", "withdrawn"):
        latest = await latest_release(session, record)
        if record.status == "withdrawn" or latest.status == "withdrawn":
            return withdrawal_notice(record, record if record.status == "withdrawn" else latest)
    if record.status != "published":
        response.headers["Cache-Control"] = "private, no-store"
        try:
            user = await current_user(request, session)
        except HTTPException:
            raise HTTPException(404, "DPP record not found") from None
        if user.role not in ("admin", "operator") and record.private_owner_id != user.id:
            raise HTTPException(404, "DPP record not found")
    return DPPRecordRead.model_validate(record)


def filtered_records(gtin, lot):
    query = (
        select(DPPRecord)
        .join(Product, DPPRecord.product_id == Product.id)
        .where(*public_record_conditions())
    )
    if gtin:
        query = query.where(Product.gtin == gtin)
    if lot:
        query = query.where(DPPRecord.lot == lot)
    return query


@router.get("/dpp", response_model=list[DPPRecordRead])
async def list_dpp(
    response: Response,
    session: AsyncSession = Depends(get_session),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    gtin: str | None = None,
    lot: str | None = None,
):
    query = filtered_records(gtin, lot)
    response.headers["X-Total-Count"] = str(
        await session.scalar(select(func.count()).select_from(query.subquery()))
    )
    return list(
        await session.scalars(
            query.order_by(DPPRecord.created_at.desc(), DPPRecord.id).offset(offset).limit(limit)
        )
    )


@router.get("/catalog/passports")
async def catalog(
    request: Request,
    response: Response,
    q: str = "",
    session: AsyncSession = Depends(get_session),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    gtin: str | None = None,
    lot: str | None = None,
):
    query = filtered_records(gtin, lot)
    term = q.strip().lower()
    identity = DPPRecord.data["identification"]
    if term:
        fields = (identity["productName"].as_string(), identity["brand"].as_string(),
                  Product.gtin, DPPRecord.lot, DPPRecord.serial)
        query = query.where(or_(*(func.lower(field).contains(term, autoescape=True) for field in fields)))

    response.headers["Cache-Control"] = "private, no-store"
    try:
        writer = await product_writer(await current_user(request, session))
    except HTTPException as exc:
        if exc.status_code not in (401, 403):
            raise
        writer = None

    cover = (
        select(RecordAttachment.id)
        .where(RecordAttachment.record_id == DPPRecord.id,
               RecordAttachment.deleted_at.is_(None), RecordAttachment.visibility == "public",
               RecordAttachment.kind == "product_image", RecordAttachment.content_type.startswith("image/"))
        .order_by(RecordAttachment.is_cover.desc(), RecordAttachment.created_at, RecordAttachment.id)
        .limit(1).correlate(DPPRecord).scalar_subquery()
    )
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    query = query.with_only_columns(
        DPPRecord.id,
        DPPRecord.product_id,
        DPPRecord.lot,
        DPPRecord.serial,
        DPPRecord.version,
        DPPRecord.status,
        DPPRecord.previous_record_id,
        identity.label("identification"),
        DPPRecord.data["composition"]["materials"].label("materials"),
        cover.label("cover_attachment_id"),
        Product.owner_id,
    )
    rows = (
        await session.execute(
            query.order_by(DPPRecord.created_at.desc(), DPPRecord.id).offset(offset).limit(limit)
        )
    ).mappings()
    items = []
    for row in rows:
        item = dict(row)
        owner_id = item.pop("owner_id")
        item["can_add_batch"] = writer is not None and (writer.role != "member" or owner_id == writer.id)
        items.append(item)
    return {"items": items, "total": total, "limit": limit, "offset": offset}
