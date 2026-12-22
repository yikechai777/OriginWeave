"""Shared trust gates; approvals and publication use the same product lock."""

import hashlib

from fastapi import HTTPException
from sqlalchemy import select, text

from opendpp.auth import audit
from opendpp.models import Supplier
from opendpp.models.claims import GTINClaim


async def lock_gtin(session, gtin):
    if session.bind.dialect.name == "postgresql":
        key = int.from_bytes(
            hashlib.sha256(("gtin-claim:" + gtin).encode()).digest()[:8], "big", signed=True
        )
        await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


async def apply_registration_claim(session, user, product):
    # Call before session.add(product) so an implicit flush cannot invert lock order.
    with session.no_autoflush:
        await lock_gtin(session, product.gtin)
        approval = await session.scalar(
            select(GTINClaim).where(GTINClaim.gtin == product.gtin, GTINClaim.status == "approved")
        )
    if approval:
        if user.role == "member" and approval.requestor_id != user.id:
            raise HTTPException(
                403,
                "This GTIN has a reviewed owner. Submit an ownership claim if you represent its legal owner",
            )
        product.owner_id = approval.requestor_id
        product.verified_owner_id = approval.requestor_id
        product.ownership_verified = True
        if user.id != approval.requestor_id:
            audit(
                session,
                user,
                "approved_gtin_registered",
                product.gtin,
                {"claim_id": str(approval.id), "owner_id": str(approval.requestor_id)},
            )


async def require_publish_ownership(session, user, product):
    # Lifecycle already holds this Product row lock; never acquire the GTIN lock here.
    if user.role == "member" and not (
        product.owner_id == user.id
        and product.verified_owner_id == user.id
        and product.ownership_verified
    ):
        raise HTTPException(
            403,
            "GTIN ownership must be reviewed before publishing. Submit an ownership claim from your workspace",
        )


async def require_supplier_verified(session, supplier_id):
    supplier = await session.scalar(
        select(Supplier)
        .where(Supplier.id == supplier_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not supplier or supplier.verification_status != "approved":
        raise HTTPException(
            403, "Supplier organization must be reviewed before issuing credentials"
        )
    return supplier
