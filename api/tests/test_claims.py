from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from opendpp.auth import current_user, hash_password
from opendpp.claims_service import (
    apply_registration_claim,
    require_publish_ownership,
    require_supplier_verified,
)
from opendpp.config import get_settings
from opendpp.main import app
from opendpp.models import DPPRecord, Product, Supplier
from opendpp.models.claims import GTINClaim
from opendpp.models.operations import AuditEvent, SupplierGrant, User
from opendpp.vc import keypair_from_seed

EVIDENCE = {
    "legal_name": "Reviewed Textile Company",
    "contact": "owner@example.com",
    "evidence": "GS1 registration and company authorization verified by reviewer",
    "evidence_url": "https://example.com/company",
    "registration_id": "REG-2026-001",
}


@pytest.fixture
async def actors(client, session_factory):
    async with session_factory() as session:
        users = {}
        for name, role in [
            ("member", "member"),
            ("other", "member"),
            ("reviewer", "admin"),
            ("issuer", "issuer"),
        ]:
            user = User(
                username=name,
                role=role,
                password_hash=hash_password("account-password-123"),
                active=True,
                email=f"{name}@example.com",
                email_verified=True,
            )
            session.add(user)
            users[name] = user
        users["admin"] = await session.scalar(select(User).where(User.username == "test-admin"))
        await session.commit()
    return users


def as_actor(users, name):
    app.dependency_overrides[current_user] = lambda: users[name]


async def claim(client, gtin="12345678"):
    result = await client.post("/api/claims", json={"gtin": gtin, **EVIDENCE})
    assert result.status_code == 201, result.text
    return result.json()


async def test_claim_private_gtin_never_exposes_other_product(client, session_factory, actors):
    async with session_factory() as session:
        product = Product(
            gtin="12345678", name="Private secret product", owner_id=actors["other"].id
        )
        session.add(product)
        await session.commit()
        private_id = product.id
    as_actor(actors, "member")
    row = await claim(client)
    assert row["status"] == "pending"
    body = (await client.get("/api/claims")).text
    assert (
        "Private secret product" not in body
        and str(private_id) not in body
        and str(actors["other"].id) not in body
    )
    assert (await client.get("/api/trust/products/12345678")).json() == {
        "gtin": "12345678",
        "ownership_verified": False,
        "legal_name": None,
    }
    assert (
        await client.post("/api/claims", json={"gtin": "12345678", **EVIDENCE})
    ).status_code == 409
    assert (
        await client.post(
            f"/api/claims/{row['id']}/review",
            json={"decision": "approve", "reason": "Reviewed legal evidence"},
        )
    ).status_code == 403
    as_actor(actors, "other")
    assert (await client.get("/api/claims")).json()["total"] == 0
    assert (await client.get("/api/claims")).headers["cache-control"] == "no-store"
    await claim(client, "87654321")


async def test_approval_transfers_owner_and_withdraws_legacy_records(
    client, session_factory, actors, textile_dpp_data
):
    async with session_factory() as session:
        product = Product(gtin="12345678", name="Legacy", owner_id=actors["other"].id)
        session.add(product)
        await session.flush()
        session.add_all(
            [
                DPPRecord(
                    product_id=product.id,
                    schema_version="textile-dpp.v1",
                    data=textile_dpp_data,
                    status="published",
                    lot="A",
                    version=1,
                ),
                DPPRecord(
                    product_id=product.id,
                    schema_version="textile-dpp.v1",
                    data={},
                    status="draft",
                    lot="B",
                    version=1,
                ),
            ]
        )
        await session.commit()
        product_id = product.id
    as_actor(actors, "member")
    first = await claim(client)
    as_actor(actors, "other")
    competing = await claim(client)
    as_actor(actors, "admin")
    response = await client.post(
        f"/api/claims/{first['id']}/review",
        json={
            "decision": "approve",
            "reason": "Verified GS1 registration and authorized representative",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    assert (
        await client.post(
            f"/api/claims/{competing['id']}/review",
            json={"decision": "approve", "reason": "Cannot approve stale submission"},
        )
    ).status_code == 409
    async with session_factory() as session:
        product = await session.get(Product, product_id)
        assert (
            product.owner_id == product.verified_owner_id == actors["member"].id
            and product.ownership_verified
        )
        assert set(
            await session.scalars(
                select(DPPRecord.status).where(DPPRecord.product_id == product_id)
            )
        ) == {"withdrawn", "discarded"}
        events = list(
            await session.scalars(
                select(AuditEvent).where(AuditEvent.action == "gtin_claim_approved")
            )
        )
        assert events[-1].details["previous_owner_id"] == str(actors["other"].id)
        assert (await session.get(GTINClaim, UUID(competing["id"]))).status == "superseded"
    assert (await client.get("/api/trust/products/12345678")).json()["legal_name"] == EVIDENCE[
        "legal_name"
    ]


async def test_preclaim_reserves_registration_and_publish_gate(client, session_factory, actors):
    as_actor(actors, "member")
    row = await claim(client)
    as_actor(actors, "admin")
    assert (
        await client.post(
            f"/api/claims/{row['id']}/review",
            json={"decision": "approve", "reason": "Verified before initial registration"},
        )
    ).status_code == 200
    async with session_factory() as session:
        assert await session.scalar(select(Product.id).where(Product.gtin == "12345678")) is None
        product = Product(gtin="12345678", name="Actual product name", owner_id=actors["other"].id)
        with pytest.raises(HTTPException) as denied:
            await apply_registration_claim(session, actors["other"], product)
        assert denied.value.status_code == 403
        await apply_registration_claim(session, actors["member"], product)
        assert product.ownership_verified and product.verified_owner_id == actors["member"].id
        await require_publish_ownership(session, actors["member"], product)
        staff_product = Product(gtin="12345678", name="Staff entered")
        await apply_registration_claim(session, actors["admin"], staff_product)
        assert staff_product.owner_id == actors["member"].id
        unverified = Product(gtin="87654321", name="Draft", owner_id=actors["member"].id)
        with pytest.raises(HTTPException):
            await require_publish_ownership(session, actors["member"], unverified)


async def test_rejection_and_self_review(client, actors):
    as_actor(actors, "admin")
    row = await claim(client)
    review = {"decision": "reject", "reason": "Registration evidence insufficient"}
    assert (await client.post(f"/api/claims/{row['id']}/review", json=review)).status_code == 403
    as_actor(actors, "reviewer")
    result = await client.post(f"/api/claims/{row['id']}/review", json=review)
    assert result.status_code == 200 and result.json()["review_reason"] == review["reason"]
    assert (await client.get("/api/trust/products/12345678")).json()["ownership_verified"] is False
    assert (await client.post(f"/api/claims/{row['id']}/review", json=review)).status_code == 409


async def test_supplier_grant_evidence_review_and_signing_gate(client, session_factory, actors):
    keys = keypair_from_seed("review-test")
    other_keys = keypair_from_seed("review-other")
    async with session_factory() as session:
        supplier = Supplier(
            name="Needs review", did=keys.did, public_key_bytes=keys.public_key_bytes
        )
        other = Supplier(
            name="No grant", did=other_keys.did, public_key_bytes=other_keys.public_key_bytes
        )
        session.add_all([supplier, other])
        await session.flush()
        session.add(SupplierGrant(user_id=actors["issuer"].id, supplier_id=supplier.id))
        await session.commit()
        supplier_id, other_id = supplier.id, other.id
        with pytest.raises(HTTPException):
            await require_supplier_verified(session, supplier_id)
    as_actor(actors, "issuer")
    eligible = (await client.get("/api/supplier-reviews/eligible")).json()
    assert [item["id"] for item in eligible] == [str(supplier_id)] and eligible[0][
        "verification_status"
    ] == "unverified"
    assert (
        await client.post("/api/supplier-reviews", json={"supplier_id": str(other_id), **EVIDENCE})
    ).status_code == 403
    result = await client.post(
        "/api/supplier-reviews", json={"supplier_id": str(supplier_id), **EVIDENCE}
    )
    assert result.status_code == 201, result.text
    review_id = result.json()["id"]
    assert (await client.get("/api/supplier-reviews")).json()["total"] == 1
    as_actor(actors, "member")
    assert (await client.get("/api/supplier-reviews")).status_code == 403
    assert (
        await client.post(
            "/api/supplier-reviews", json={"supplier_id": str(supplier_id), **EVIDENCE}
        )
    ).status_code == 403
    as_actor(actors, "admin")
    result = await client.post(
        f"/api/supplier-reviews/{review_id}/review",
        json={"decision": "approve", "reason": "Verified organization and supplier identity"},
    )
    assert result.status_code == 200, result.text
    public = (await client.get(f"/api/trust/suppliers/{supplier_id}")).json()
    assert (
        public["verification_status"] == "approved"
        and "evidence" not in public
        and "contact" not in public
    )
    async with session_factory() as session:
        assert (
            await require_supplier_verified(session, supplier_id)
        ).verification_status == "approved"
        assert list(await session.scalars(select(SupplierGrant.user_id))) == [actors["issuer"].id]
        assert (await session.get(User, actors["issuer"].id)).role == "issuer"


async def test_claim_validation_origin_and_private_limits(client, actors):
    as_actor(actors, "member")
    for extra in (
        {"evidence_url": "http://example.com/registration"},
        {"evidence_url": "https://user:secret@example.com/registration"},
        {"evidence": "short"},
        {"status": "approved"},
        {"gtin": "invalid"},
    ):
        result = await client.post("/api/claims", json={"gtin": "12345678", **EVIDENCE, **extra})
        assert result.status_code == 422, result.text
    app.dependency_overrides.pop(current_user)
    response = await client.post(
        "/api/auth/login",
        headers={"Origin": get_settings().cors_origins[0]},
        json={"username": "member", "password": "account-password-123"},
    )
    assert response.status_code == 200, response.text
    result = await client.post(
        "/api/claims",
        headers={"Origin": "https://evil.example"},
        json={"gtin": "12345678", **EVIDENCE},
    )
    assert result.status_code == 403 and result.headers["cache-control"] == "no-store"
    assert (await client.get("/api/claims?limit=101")).status_code == 422


async def test_supplier_admin_submission_requires_different_reviewer(
    client, session_factory, actors
):
    keys = keypair_from_seed("admin-supplier-review")
    async with session_factory() as session:
        supplier = Supplier(
            name="Admin submitted organization",
            did=keys.did,
            public_key_bytes=keys.public_key_bytes,
        )
        session.add(supplier)
        await session.commit()
        supplier_id = supplier.id
    as_actor(actors, "admin")
    result = await client.post(
        "/api/supplier-reviews", json={"supplier_id": str(supplier_id), **EVIDENCE}
    )
    assert result.status_code == 201
    identifier = result.json()["id"]
    review = {"decision": "approve", "reason": "Reviewed by independent administrator"}
    assert (
        await client.post(f"/api/supplier-reviews/{identifier}/review", json=review)
    ).status_code == 403
    as_actor(actors, "reviewer")
    assert (
        await client.post(f"/api/supplier-reviews/{identifier}/review", json=review)
    ).status_code == 200
    assert (
        await client.post(f"/api/supplier-reviews/{identifier}/review", json=review)
    ).status_code == 409
    async with session_factory() as session:
        assert not list(await session.scalars(select(SupplierGrant)))


async def test_later_claim_can_replace_prior_approval_without_leaking_review_note(
    client, session_factory, actors
):
    as_actor(actors, "member")
    first = await claim(client)
    as_actor(actors, "admin")
    assert (
        await client.post(
            f"/api/claims/{first['id']}/review",
            json={"decision": "approve", "reason": "First reviewed owner"},
        )
    ).status_code == 200
    as_actor(actors, "other")
    second = await claim(client)
    as_actor(actors, "admin")
    result = await client.post(
        f"/api/claims/{second['id']}/review",
        json={"decision": "approve", "reason": "Private review contact: confidential@example.com"},
    )
    assert result.status_code == 200, result.text
    async with session_factory() as session:
        active = list(
            await session.scalars(
                select(GTINClaim).where(
                    GTINClaim.gtin == "12345678", GTINClaim.status == "approved"
                )
            )
        )
        assert len(active) == 1 and active[0].requestor_id == actors["other"].id
        assert (await session.get(GTINClaim, UUID(first["id"]))).status == "superseded"
    assert "confidential" not in (await client.get("/api/trust/products/12345678")).text
