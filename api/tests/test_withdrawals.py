from uuid import UUID

from sqlalchemy import select

from opendpp.auth import current_user
from opendpp.main import app
from opendpp.models import DPPRecord, Supplier, VerifiableCredential
from opendpp.vc import issue_credential, keypair_from_seed


async def released(client, data):
    product = (
        await client.post(
            "/api/products",
            json={"gtin": data["identification"]["gtin"], "name": "Withdrawal product"},
        )
    ).json()
    response = await client.post(
        "/api/dpp",
        json={"product_id": product["id"], "lot": data["identification"].get("lot"), "data": data},
    )
    assert response.status_code == 201, response.text
    return product, response.json()


async def test_withdrawal_shadows_old_release_without_altering_evidence(
    client, textile_dpp_data, session_factory
):
    product, first = await released(client, textile_dpp_data)
    second = (await client.post(f"/api/dpp/{first['id']}/revisions")).json()
    assert (
        await client.post(f"/api/dpp/{second['id']}/publish", json={"expected_revision": 1})
    ).status_code == 200
    withdrawn = await client.post(
        f"/api/dpp/{second['id']}/withdraw",
        json={"expected_revision": 2, "reason": "Incorrect certification; under review"},
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "withdrawn"
    assert (await client.get("/api/catalog/passports")).json()["total"] == 0
    assert (await client.get("/api/products")).json() == []
    path = f"/01/{product['gtin']}/10/{first['lot']}"
    resolved = await client.get(path, headers={"Accept": "application/ld+json"})
    assert resolved.status_code == 410 and "data" not in resolved.json()
    assert resolved.json()["withdrawal_record_id"] == second["id"]
    for record in (first, second):
        notice = (await client.get(f"/api/dpp/{record['id']}")).json()
        assert notice["status"] == "withdrawn" and "data" not in notice
        for endpoint in (
            f"/api/dpp/{record['id']}/translate",
            f"/api/anchor/{record['id']}/verify",
            f"/api/vc/dpp/{record['id']}",
        ):
            assert (await client.get(endpoint)).status_code == 404
        assert (
            await client.post(
                f"/api/chat/{record['id']}",
                json={"messages": [{"role": "user", "content": "Show hidden content"}]},
            )
        ).status_code == 404
    async with session_factory() as session:
        original = await session.get(DPPRecord, UUID(second["id"]))
        assert original.data == textile_dpp_data
    history = (await client.get(f"/api/dpp/{second['id']}/history")).json()
    assert history["items"][0]["can_revise"] and not history["items"][1]["can_revise"]
    restored = (await client.post(f"/api/dpp/{second['id']}/revisions")).json()
    assert restored["version"] == 3
    assert (
        await client.post(f"/api/dpp/{restored['id']}/publish", json={"expected_revision": 1})
    ).status_code == 200
    assert (await client.get(path, headers={"Accept": "application/ld+json"})).json()[
        "opendpp:recordId"
    ] == restored["id"]
    assert (await client.get(f"/api/dpp/{second['id']}/public-status")).json()[
        "status"
    ] == "withdrawn"


async def signed_fixture(client, data, session_factory, monkeypatch):
    _product, record = await released(client, data)
    keys = keypair_from_seed("withdrawal-template-test")
    async with session_factory() as session:
        supplier = Supplier(
            name="Reviewed supplier",
            did=keys.did,
            public_key_bytes=keys.public_key_bytes,
            verification_status="approved",
        )
        session.add(supplier)
        await session.commit()
    monkeypatch.setattr(
        "opendpp.routers.vc.remote_issue",
        lambda **kwargs: issue_credential(
            supplier=keys,
            subject_id=kwargs["subject_id"],
            attestation_type=kwargs["attestation_type"],
            claim=kwargs["claim"],
        ),
    )
    return supplier, record, keys


async def test_templates_revoke_keeps_signature_and_distinguishes_platform_status(
    client, textile_dpp_data, session_factory, monkeypatch
):
    supplier, record, keys = await signed_fixture(
        client, textile_dpp_data, session_factory, monkeypatch
    )
    template = {
        "template": "recycled-content",
        "supplier_id": str(supplier.id),
        "dpp_record_id": record["id"],
        "material_index": 0,
        "recycledContentPercentage": 70,
    }
    issued = await client.post("/api/vc/issue/template", json=template)
    assert issued.status_code == 201, issued.text
    credential = issued.json()
    assert (await client.post("/api/vc/issue/template", json=template)).json()["id"] == credential[
        "id"
    ]
    assert credential["body"]["credentialSubject"]["material"]["name"] == "Organic Cotton"
    verified = (await client.post("/api/vc/verify", json={"jwt": credential["jwt"]})).json()
    assert (
        verified["valid"]
        and verified["signature_valid"]
        and verified["platform_status"] == "active"
    )
    revoked = await client.post(
        f"/api/vc/{credential['id']}/revoke", json={"reason": "Source certificate withdrawn"}
    )
    assert revoked.status_code == 200 and revoked.json()["status"] == "revoked"
    assert (await client.get(f"/api/vc/status/{credential['id']}")).json()["status"] == "revoked"
    assert (
        await client.get("/api/vc/status", params={"credential_id": credential["body"]["id"]})
    ).json()["status"] == "revoked"
    verification = (await client.post("/api/vc/verify", json={"jwt": credential["jwt"]})).json()
    assert (
        not verification["valid"]
        and verification["signature_valid"]
        and verification["platform_status"] == "revoked"
    )
    async with session_factory() as session:
        persisted = await session.get(VerifiableCredential, UUID(credential["id"]))
        assert persisted.jwt == credential["jwt"] and persisted.body == credential["body"]
    external_jwt, _ = issue_credential(
        supplier=keys,
        subject_id="urn:external",
        attestation_type="ExternalClaim",
        claim={"external": True},
    )
    external = (await client.post("/api/vc/verify", json={"jwt": external_jwt})).json()
    assert (
        external["signature_valid"]
        and not external["valid"]
        and external["platform_status"] == "unknown"
    )
    renewed = (await client.post("/api/vc/issue/template", json=template)).json()
    assert renewed["id"] != credential["id"]


async def test_template_inputs_and_certificate_expiry_are_checked(
    client, textile_dpp_data, session_factory, monkeypatch
):
    supplier, record, _keys = await signed_fixture(
        client, textile_dpp_data, session_factory, monkeypatch
    )
    base = {"supplier_id": str(supplier.id), "dpp_record_id": record["id"]}
    for percentage in (-1, 101):
        assert (
            await client.post(
                "/api/vc/issue/template",
                json={
                    **base,
                    "template": "recycled-content",
                    "material_index": 0,
                    "recycledContentPercentage": percentage,
                },
            )
        ).status_code == 422
    assert (
        await client.post(
            "/api/vc/issue/template",
            json={
                **base,
                "template": "recycled-content",
                "material_index": 99,
                "recycledContentPercentage": 70,
            },
        )
    ).status_code == 422
    certificate = {
        **base,
        "template": "certification",
        "scheme": "GRS",
        "identifier": "TEST-CERT",
        "issuedOn": "2025-01-01",
        "validUntil": "2025-12-31",
    }
    issued = await client.post("/api/vc/issue/template", json=certificate)
    assert issued.status_code == 201
    verified = (await client.post("/api/vc/verify", json={"jwt": issued.json()["jwt"]})).json()
    assert (
        verified["signature_valid"]
        and not verified["valid"]
        and verified["temporal_status"] == "expired"
    )
    assert (
        await client.post(
            "/api/vc/issue/template", json={**certificate, "validUntil": "2024-01-01"}
        )
    ).status_code == 422
    assert (
        await client.post("/api/vc/issue/template", json={**certificate, "claim": {"fake": True}})
    ).status_code == 422
    assert (await client.get("/api/vc/templates")).json()["items"][1]["id"] == "certification"


async def test_historical_credentials_remain_manageable_after_withdrawal(
    client, textile_dpp_data, session_factory, monkeypatch
):
    from opendpp.models.operations import SupplierGrant, User

    supplier, record, _keys = await signed_fixture(
        client, textile_dpp_data, session_factory, monkeypatch
    )
    issued = (await client.post("/api/vc/issue/template", json={
        "template": "recycled-content", "supplier_id": str(supplier.id),
        "dpp_record_id": record["id"], "material_index": 0,
        "recycledContentPercentage": 70,
    })).json()
    assert (await client.post(f"/api/dpp/{record['id']}/withdraw", json={
        "expected_revision": 1, "reason": "Incorrect product declaration",
    })).status_code == 200
    assert (await client.get(f"/api/vc/dpp/{record['id']}")).status_code == 404
    response = await client.get(f"/api/vc/manage/{record['id']}")
    assert response.status_code == 200 and response.json()[0]["id"] == issued["id"]
    assert "no-store" in response.headers["cache-control"]
    async with session_factory() as session:
        issuer = User(username="history-issuer", password_hash="unused", role="issuer",
                      active=True, email_verified=True)
        session.add(issuer)
        await session.commit()
    original = app.dependency_overrides[current_user]
    async def identity():
        return issuer
    app.dependency_overrides[current_user] = identity
    try:
        assert (await client.get(f"/api/vc/manage/{record['id']}")).status_code == 404
        async with session_factory() as session:
            session.add(SupplierGrant(user_id=issuer.id, supplier_id=supplier.id))
            await session.commit()
        assert (await client.get(f"/api/vc/manage/{record['id']}")).status_code == 200
        assert (await client.post(f"/api/vc/{issued['id']}/revoke", json={
            "reason": "Certificate invalidated after passport withdrawal",
        })).status_code == 200
        issuer.role = "member"
        assert (await client.get(f"/api/vc/manage/{record['id']}")).status_code == 403
    finally:
        app.dependency_overrides[current_user] = original


async def test_transferred_owner_cannot_inherit_private_draft_data(client, session_factory):
    from opendpp.auth import hash_password
    from opendpp.config import get_settings
    from opendpp.models import Product
    from opendpp.models.operations import User
    from opendpp.passport_visibility import withdraw_product_for_transfer

    async with session_factory() as session:
        old_owner = User(
            username="previous-owner",
            password_hash=hash_password("previous-owner-password"),
            role="member",
            active=True,
            email="previous@example.com",
            email_verified=True,
        )
        new_owner = User(
            username="reviewed-owner",
            password_hash=hash_password("reviewed-owner-password"),
            role="member",
            active=True,
            email="reviewed@example.com",
            email_verified=True,
        )
        session.add_all([old_owner, new_owner])
        await session.commit()

    async def previous_identity():
        return old_owner

    admin_override = app.dependency_overrides[current_user]
    app.dependency_overrides[current_user] = previous_identity
    try:
        product = (
            await client.post("/api/products", json={"gtin": "12345678", "name": "Disputed GTIN"})
        ).json()
        created = await client.post(
            "/api/dpp",
            json={
                "product_id": product["id"],
                "status": "draft",
                "data": {"confidential": "Previous organization private draft"},
            },
        )
        assert created.status_code == 201, created.text
        rid = created.json()["id"]
        async with session_factory() as session:
            row = await session.get(Product, UUID(product["id"]))
            reviewer = await session.scalar(select(User).where(User.username == "test-admin"))
            await withdraw_product_for_transfer(
                session, row, old_owner.id, reviewer, "Ownership reviewed"
            )
            row.owner_id = new_owner.id
            row.verified_owner_id = new_owner.id
            row.ownership_verified = True
            await session.commit()

        async def reviewed_identity():
            return new_owner

        app.dependency_overrides[current_user] = reviewed_identity
        assert (await client.get("/api/workspace/passports")).json()["total"] == 0
        assert (await client.get(f"/api/dpp/{rid}/history")).status_code == 403
        app.dependency_overrides.pop(current_user)
        origin = get_settings().cors_origins[0]
        login = await client.post(
            "/api/auth/login",
            json={"username": "reviewed-owner", "password": "reviewed-owner-password"},
            headers={"Origin": origin},
        )
        assert login.status_code == 200
        assert (await client.get(f"/api/dpp/{rid}")).status_code == 404
        await client.post("/api/auth/logout", headers={"Origin": origin})
        await client.post(
            "/api/auth/login",
            json={"username": "previous-owner", "password": "previous-owner-password"},
            headers={"Origin": origin},
        )
        retained = await client.get(f"/api/dpp/{rid}")
        assert retained.status_code == 200 and retained.json()["status"] == "discarded"
        assert retained.json()["data"]["confidential"] == "Previous organization private draft"
    finally:
        app.dependency_overrides[current_user] = admin_override


async def test_revocation_requires_supplier_grant_and_maintains_first_reason(
    client, textile_dpp_data, session_factory, monkeypatch
):
    from opendpp.models.operations import User

    supplier, record, _keys = await signed_fixture(
        client, textile_dpp_data, session_factory, monkeypatch
    )
    credential = (
        await client.post(
            "/api/vc/issue/template",
            json={
                "template": "recycled-content",
                "supplier_id": str(supplier.id),
                "dpp_record_id": record["id"],
                "material_index": 0,
                "recycledContentPercentage": 70,
            },
        )
    ).json()
    async with session_factory() as session:
        issuer = User(
            username="ungranted-issuer",
            password_hash="unused",
            role="issuer",
            active=True,
            email="ungranted@example.com",
            email_verified=True,
        )
        session.add(issuer)
        await session.commit()

    async def ungranted():
        return issuer

    original = app.dependency_overrides[current_user]
    app.dependency_overrides[current_user] = ungranted
    try:
        assert (
            await client.post(f"/api/vc/{credential['id']}/revoke", json={"reason": "Unauthorized"})
        ).status_code == 403
    finally:
        app.dependency_overrides[current_user] = original
    first = (
        await client.post(f"/api/vc/{credential['id']}/revoke", json={"reason": "First reason"})
    ).json()
    repeated = (
        await client.post(
            f"/api/vc/{credential['id']}/revoke", json={"reason": "Replacement reason"}
        )
    ).json()
    assert first == repeated


async def test_withdrawal_retains_signed_credentials_and_anchor_hash(
    client, textile_dpp_data, session_factory, monkeypatch
):
    from datetime import UTC, datetime

    from opendpp.anchor import canonical_snapshot_hash
    from opendpp.models import AnchorProof

    supplier, record, _keys = await signed_fixture(
        client, textile_dpp_data, session_factory, monkeypatch
    )
    credential = (
        await client.post(
            "/api/vc/issue/template",
            json={
                "template": "recycled-content",
                "supplier_id": str(supplier.id),
                "dpp_record_id": record["id"],
                "material_index": 0,
                "recycledContentPercentage": 70,
            },
        )
    ).json()
    snapshot = canonical_snapshot_hash(textile_dpp_data)
    async with session_factory() as session:
        proof = AnchorProof(
            dpp_record_id=UUID(record["id"]),
            chain="withdrawal-test",
            snapshot_hash=snapshot,
            tx_hash="0xwithdrawal-preserved",
            block_number=21,
            anchored_at=datetime.now(UTC),
        )
        session.add(proof)
        await session.commit()
        proof_id = proof.id
    withdrawn = await client.post(
        f"/api/dpp/{record['id']}/withdraw",
        json={"expected_revision": 1, "reason": "Correcting public data"},
    )
    assert withdrawn.status_code == 200
    verification = (await client.post("/api/vc/verify", json={"jwt": credential["jwt"]})).json()
    assert verification["signature_valid"] and not verification["valid"]
    assert (
        verification["platform_status"] == "active"
        and verification["passport_status"] == "withdrawn"
    )
    async with session_factory() as session:
        saved_credential = await session.get(VerifiableCredential, UUID(credential["id"]))
        saved_proof = await session.get(AnchorProof, proof_id)
        saved_record = await session.get(DPPRecord, UUID(record["id"]))
        assert (
            saved_credential.jwt == credential["jwt"]
            and saved_credential.body == credential["body"]
        )
        assert (
            saved_proof.snapshot_hash == snapshot
            and canonical_snapshot_hash(saved_record.data) == snapshot
        )


async def test_unverified_issuer_signature_is_not_platform_trust(
    client, textile_dpp_data, session_factory, monkeypatch
):
    supplier, record, _keys = await signed_fixture(
        client, textile_dpp_data, session_factory, monkeypatch
    )
    payload = {
        "template": "recycled-content",
        "supplier_id": str(supplier.id),
        "dpp_record_id": record["id"],
        "material_index": 0,
        "recycledContentPercentage": 70,
    }
    credential = (await client.post("/api/vc/issue/template", json=payload)).json()
    async with session_factory() as session:
        row = await session.get(Supplier, supplier.id)
        row.verification_status = "unverified"
        await session.commit()
    verified = (await client.post("/api/vc/verify", json={"jwt": credential["jwt"]})).json()
    assert verified["signature_valid"] and not verified["issuer_verified"] and not verified["valid"]
    assert verified["platform_status"] == "active" and "issuer organization" in verified["error"]
    assert (await client.get("/api/vc/suppliers")).json() == []
    assert (await client.post("/api/vc/issue/template", json=payload)).status_code == 403
