"""Private ownership reviews and minimal public verification labels."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.auth import NoStoreAuthRoute, audit, current_user, product_writer, require_verified
from opendpp.claims_service import lock_gtin
from opendpp.db import get_session
from opendpp.models import Product, Supplier
from opendpp.models.claims import GTINClaim, SupplierReview
from opendpp.models.operations import SupplierGrant, User

router = APIRouter(prefix="/api", tags=["ownership reviews"], route_class=NoStoreAuthRoute)


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    legal_name: str = Field(min_length=2, max_length=255)
    contact: str = Field(min_length=3, max_length=254)
    evidence: str = Field(min_length=10, max_length=10000)
    evidence_url: str | None = Field(default=None, max_length=2048)
    registration_id: str | None = Field(default=None, max_length=255)

    @field_validator("legal_name", "contact", "evidence", "registration_id")
    @classmethod
    def nonblank(cls, value):
        if value is not None and (not value.strip() or value != value.strip()):
            raise ValueError("Use non-empty text without leading or trailing whitespace")
        return value

    @field_validator("evidence_url")
    @classmethod
    def https_evidence(cls, value):
        if value is not None:
            url = HttpUrl(value)
            if url.scheme != "https" or url.username or url.password:
                raise ValueError("Evidence links must use HTTPS without embedded credentials")
        return value


class ClaimCreate(Evidence):
    gtin: str = Field(pattern=r"^[0-9]{8}$|^[0-9]{12}$|^[0-9]{13}$|^[0-9]{14}$")


class SupplierReviewCreate(Evidence):
    supplier_id: uuid.UUID


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=3, max_length=2000)

    @field_validator("reason")
    @classmethod
    def reason_not_blank(cls, value):
        if not value.strip():
            raise ValueError("A review reason is required")
        return value


async def reviewer(user: User = Depends(current_user)):
    require_verified(user)
    if user.role != "admin":
        raise HTTPException(403, "Administrator review required")
    return user


async def supplier_access(session, user, supplier_id):
    require_verified(user)
    if user.role != "admin" and not (
        user.role == "issuer" and await session.get(SupplierGrant, (user.id, supplier_id))
    ):
        raise HTTPException(403, "A supplier grant is required to submit organization evidence")


def review_item(row, user):
    return {
        name: getattr(row, name)
        for name in (
            "id",
            "requestor_id",
            "legal_name",
            "contact",
            "evidence",
            "evidence_url",
            "registration_id",
            "status",
            "reviewer_id",
            "review_reason",
            "created_at",
            "reviewed_at",
        )
    } | {"is_own_submission": row.requestor_id == user.id} | ({"gtin": row.gtin} if isinstance(row, GTINClaim) else {"supplier_id": row.supplier_id})


async def page(session, query, model, limit, offset, user):
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = await session.scalars(
        query.order_by(model.created_at.desc(), model.id).offset(offset).limit(limit)
    )
    return {
        "items": [review_item(row, user) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/claims", status_code=201)
async def submit_claim(
    payload: ClaimCreate,
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
):
    await lock_gtin(session, payload.gtin)
    if await session.scalar(
        select(GTINClaim.id).where(
            GTINClaim.gtin == payload.gtin,
            GTINClaim.requestor_id == user.id,
            GTINClaim.status == "pending",
        )
    ):
        raise HTTPException(409, "You already have a pending claim for this GTIN")
    row = GTINClaim(**payload.model_dump(), requestor_id=user.id)
    session.add(row)
    await session.flush()
    audit(session, user, "gtin_claim_submitted", str(row.id), {"gtin": row.gtin})
    await session.commit()
    return review_item(row, user)


@router.get("/claims")
async def list_claims(
    user: User = Depends(product_writer),
    session: AsyncSession = Depends(get_session),
    status: str | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    query = select(GTINClaim)
    if user.role != "admin":
        query = query.where(GTINClaim.requestor_id == user.id)
    if status:
        query = query.where(GTINClaim.status == status)
    return await page(session, query, GTINClaim, limit, offset, user)


@router.post("/claims/{claim_id}/review")
async def review_claim(
    claim_id: uuid.UUID,
    payload: ReviewDecision,
    user: User = Depends(reviewer),
    session: AsyncSession = Depends(get_session),
):
    initial = await session.get(GTINClaim, claim_id)
    if not initial:
        raise HTTPException(404, "Claim not found")
    await lock_gtin(session, initial.gtin)
    row = await session.scalar(
        select(GTINClaim)
        .where(GTINClaim.id == claim_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row.requestor_id == user.id:
        raise HTTPException(403, "You cannot review your own submission")
    if row.status != "pending":
        raise HTTPException(409, "This claim has already been resolved")
    claimant = await session.get(User, row.requestor_id)
    if payload.decision == "approve" and (
        not claimant or not claimant.active or not claimant.email_verified
    ):
        raise HTTPException(409, "The requesting account is unavailable")
    now = datetime.now(UTC)
    old_owner = None
    if payload.decision == "approve":
        product = await session.scalar(
            select(Product)
            .where(Product.gtin == row.gtin)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if product:
            old_owner = product.owner_id
            if old_owner != row.requestor_id:
                from opendpp.passport_visibility import withdraw_product_for_transfer

                await withdraw_product_for_transfer(
                    session,
                    product,
                    old_owner,
                    user,
                    "Withdrawn after a reviewed ownership transfer. The new owner must publish a new passport.",
                )
            product.owner_id = row.requestor_id
            product.verified_owner_id = row.requestor_id
            product.ownership_verified = True
        await session.execute(
            update(GTINClaim)
            .where(
                GTINClaim.gtin == row.gtin,
                GTINClaim.id != row.id,
                GTINClaim.status == "approved",
            )
            .values(status="superseded")
        )
        await session.execute(
            update(GTINClaim)
            .where(
                GTINClaim.gtin == row.gtin, GTINClaim.id != row.id, GTINClaim.status == "pending"
            )
            .values(
                status="superseded",
                reviewer_id=user.id,
                reviewed_at=now,
                review_reason="Another ownership claim for this GTIN was approved",
            )
        )
    row.status = "approved" if payload.decision == "approve" else "rejected"
    row.reviewer_id = user.id
    row.review_reason = payload.reason
    row.reviewed_at = now
    audit(
        session,
        user,
        "gtin_claim_" + row.status,
        str(row.id),
        {
            "gtin": row.gtin,
            "previous_owner_id": str(old_owner) if old_owner else None,
            "verified_owner_id": str(row.requestor_id) if payload.decision == "approve" else None,
        },
    )
    await session.commit()
    return review_item(row, user)


@router.get("/supplier-reviews/eligible")
async def eligible_suppliers(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
):
    require_verified(user)
    if user.role not in ("admin", "issuer"):
        raise HTTPException(403, "Supplier access required")
    query = select(Supplier)
    if user.role != "admin":
        query = query.join(SupplierGrant, SupplierGrant.supplier_id == Supplier.id).where(
            SupplierGrant.user_id == user.id
        )
    rows = await session.scalars(query.order_by(Supplier.name, Supplier.id))
    return [
        {"id": row.id, "name": row.name, "verification_status": row.verification_status}
        for row in rows
    ]


@router.post("/supplier-reviews", status_code=201)
async def submit_supplier_review(
    payload: SupplierReviewCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    await supplier_access(session, user, payload.supplier_id)
    supplier = await session.get(Supplier, payload.supplier_id, with_for_update=True)
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    if await session.scalar(
        select(SupplierReview.id).where(
            SupplierReview.supplier_id == supplier.id, SupplierReview.status == "pending"
        )
    ):
        raise HTTPException(409, "A review is already pending for this supplier")
    row = SupplierReview(**payload.model_dump(), requestor_id=user.id)
    supplier.verification_status = "pending"
    session.add(row)
    await session.flush()
    audit(
        session, user, "supplier_review_submitted", str(row.id), {"supplier_id": str(supplier.id)}
    )
    await session.commit()
    return review_item(row, user)


@router.get("/supplier-reviews")
async def list_supplier_reviews(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    status: str | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    require_verified(user)
    if user.role not in ("admin", "issuer"):
        raise HTTPException(403, "Supplier access required")
    query = select(SupplierReview)
    if user.role != "admin":
        query = query.join(
            SupplierGrant, SupplierGrant.supplier_id == SupplierReview.supplier_id
        ).where(SupplierGrant.user_id == user.id)
    if status:
        query = query.where(SupplierReview.status == status)
    return await page(session, query, SupplierReview, limit, offset, user)


@router.post("/supplier-reviews/{review_id}/review")
async def review_supplier(
    review_id: uuid.UUID,
    payload: ReviewDecision,
    user: User = Depends(reviewer),
    session: AsyncSession = Depends(get_session),
):
    initial = await session.get(SupplierReview, review_id)
    if not initial:
        raise HTTPException(404, "Supplier review not found")
    supplier = await session.get(Supplier, initial.supplier_id, with_for_update=True)
    row = await session.scalar(
        select(SupplierReview)
        .where(SupplierReview.id == review_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row.requestor_id == user.id:
        raise HTTPException(403, "You cannot review your own submission")
    if row.status != "pending":
        raise HTTPException(409, "This supplier review has already been resolved")
    row.status = "approved" if payload.decision == "approve" else "rejected"
    row.reviewer_id = user.id
    row.review_reason = payload.reason
    row.reviewed_at = datetime.now(UTC)
    supplier.verification_status = row.status
    audit(
        session,
        user,
        "supplier_review_" + row.status,
        str(row.id),
        {"supplier_id": str(supplier.id)},
    )
    await session.commit()
    return review_item(row, user)


@router.get("/trust/products/{gtin}")
async def public_ownership(gtin: str, session: AsyncSession = Depends(get_session)):
    product = await session.scalar(select(Product).where(Product.gtin == gtin))
    row = await session.scalar(
        select(GTINClaim).where(GTINClaim.gtin == gtin, GTINClaim.status == "approved")
    )
    verified = bool(
        row
        and (
            not product
            or (
                product.ownership_verified
                and product.owner_id == product.verified_owner_id == row.requestor_id
            )
        )
    )
    return {
        "gtin": gtin,
        "ownership_verified": verified,
        "legal_name": row.legal_name if verified else None,
    }


@router.get("/trust/suppliers/{supplier_id}")
async def public_supplier(supplier_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    supplier = await session.get(Supplier, supplier_id)
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    row = await session.scalar(
        select(SupplierReview)
        .where(SupplierReview.supplier_id == supplier_id, SupplierReview.status == "approved")
        .order_by(SupplierReview.reviewed_at.desc())
        .limit(1)
    )
    return {
        "supplier_id": supplier_id,
        "verification_status": supplier.verification_status,
        "legal_name": row.legal_name
        if row and supplier.verification_status == "approved"
        else None,
    }
