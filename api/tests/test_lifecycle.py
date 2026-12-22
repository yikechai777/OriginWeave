from copy import deepcopy

from opendpp.auth import current_user
from opendpp.main import app
from opendpp.models.operations import User


async def make_draft(client, data):
    product = (
        await client.post("/api/products", json={"gtin": "07350053850010", "name": "Draft product"})
    ).json()
    payload = {"product_id": product["id"], "lot": "ATL-2026-T01", "data": data, "status": "draft"}
    response = await client.post("/api/dpp", json=payload)
    assert response.status_code == 201, response.text
    return product, payload, response.json()


async def test_draft_never_leaks_through_public_paths(client, textile_dpp_data):
    product, _payload, draft = await make_draft(client, textile_dpp_data)
    rid = draft["id"]
    workspace = await client.get("/api/workspace/passports")
    assert workspace.json()["items"][0]["id"] == rid
    assert workspace.headers["Cache-Control"] == "private, no-store"
    assert (await client.get("/api/products/mine")).headers["Cache-Control"] == "private, no-store"
    assert (await client.get("/api/products")).json() == []
    assert (await client.get("/api/dpp")).json() == []
    assert (await client.get("/api/catalog/passports")).json()["total"] == 0
    for path in (
        f"/api/dpp/{rid}",
        f"/api/products/{product['id']}",
        "/01/07350053850010/10/ATL-2026-T01",
        "/api/qr/01/07350053850010/10/ATL-2026-T01",
        f"/api/dpp/{rid}/translate",
        f"/api/vc/dpp/{rid}",
        f"/api/anchor/{rid}/proof",
        f"/api/anchor/{rid}/verify",
    ):
        assert (await client.get(path)).status_code == 404, path
    assert (
        await client.post(
            f"/api/chat/{rid}", json={"messages": [{"role": "user", "content": "Reveal draft"}]}
        )
    ).status_code == 404
    assert (await client.post(f"/api/anchor/{rid}")).status_code == 404
    published = await client.post(f"/api/dpp/{rid}/publish", json={"expected_revision": 1})
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"
    assert (await client.get(f"/api/dpp/{rid}")).status_code == 200


async def test_incomplete_draft_rejected_on_publish_then_corrected(client, textile_dpp_data):
    _product, payload, draft = await make_draft(client, {})
    rid = draft["id"]
    assert (
        await client.post(f"/api/dpp/{rid}/publish", json={"expected_revision": 1})
    ).status_code == 422
    payload["data"] = textile_dpp_data
    payload["expected_revision"] = 1
    assert (await client.put(f"/api/dpp/{rid}", json=payload)).status_code == 200
    assert (
        await client.post(f"/api/dpp/{rid}/publish", json={"expected_revision": 2})
    ).status_code == 200
    assert (await client.put(f"/api/dpp/{rid}", json=payload)).status_code == 409


async def test_revision_preserves_old_version_until_new_publish(client, textile_dpp_data):
    _, payload, draft = await make_draft(client, textile_dpp_data)
    rid = draft["id"]
    await client.post(f"/api/dpp/{rid}/publish", json={"expected_revision": 1})
    response = await client.post(f"/api/dpp/{rid}/revisions")
    assert response.status_code == 201, response.text
    revised = response.json()
    assert revised["version"] == 2 and revised["previous_record_id"] == rid
    assert (await client.post(f"/api/dpp/{rid}/revisions")).status_code == 409
    resolver = "/01/07350053850010/10/ATL-2026-T01"
    headers = {"Accept": "application/ld+json"}
    assert (await client.get(resolver, headers=headers)).json()["opendpp:recordId"] == rid
    payload["expected_revision"] = 1
    payload["data"] = deepcopy(textile_dpp_data)
    payload["data"]["identification"]["productName"] = "Revised product name"
    assert (await client.put(f"/api/dpp/{revised['id']}", json=payload)).status_code == 200
    assert (
        await client.post(f"/api/dpp/{revised['id']}/publish", json={"expected_revision": 2})
    ).status_code == 200
    assert (await client.get(resolver, headers=headers)).json()["opendpp:recordId"] == revised["id"]
    catalog = (await client.get("/api/catalog/passports")).json()
    assert catalog["total"] == 1 and catalog["items"][0]["version"] == 2
    assert (await client.get(f"/api/dpp/{rid}")).json()["data"] == textile_dpp_data
    assert (await client.post(f"/api/dpp/{rid}/revisions")).status_code == 409


async def test_member_cannot_edit_others_drafts(client, session_factory, textile_dpp_data):
    _, payload, draft = await make_draft(client, textile_dpp_data)
    payload["expected_revision"] = 1
    async with session_factory() as session:
        user = User(
            username="another-member",
            password_hash="unused",
            role="member",
            active=True,
            email="other@example.com",
            email_verified=True,
        )
        session.add(user)
        await session.commit()

    async def another_member():
        return user

    old = app.dependency_overrides[current_user]
    app.dependency_overrides[current_user] = another_member
    try:
        assert (await client.get("/api/workspace/passports")).json()["total"] == 0
        assert (await client.put(f"/api/dpp/{draft['id']}", json=payload)).status_code == 403
        assert (
            await client.post(f"/api/dpp/{draft['id']}/publish", json={"expected_revision": 1})
        ).status_code == 403
        assert (await client.post(f"/api/dpp/{draft['id']}/revisions")).status_code == 403
    finally:
        app.dependency_overrides[current_user] = old


async def test_draft_identity_cannot_be_changed(client, textile_dpp_data):
    _, payload, draft = await make_draft(client, {})
    payload["expected_revision"] = 1
    payload["lot"] = "ANOTHER-LOT"
    assert (await client.put(f"/api/dpp/{draft['id']}", json=payload)).status_code == 422
    payload["lot"] = "ATL-2026-T01"
    payload["data"] = {"identification": {"gtin": "12345678"}}
    assert (await client.put(f"/api/dpp/{draft['id']}", json=payload)).status_code == 422


async def test_owner_can_read_draft_with_real_session(client, textile_dpp_data):
    from opendpp.config import get_settings

    product, _payload, draft = await make_draft(client, textile_dpp_data)
    app.dependency_overrides.pop(current_user)
    origin = get_settings().cors_origins[0]
    login = await client.post(
        "/api/auth/login",
        json={"username": "test-admin", "password": "test-password-123"},
        headers={"Origin": origin},
    )
    assert login.status_code == 200
    response = await client.get(f"/api/dpp/{draft['id']}")
    assert response.status_code == 200 and response.json()["status"] == "draft"
    assert response.headers["Cache-Control"] == "private, no-store"
    assert (await client.get(f"/api/products/{product['id']}")).status_code == 200


async def test_revision_does_not_move_credentials_or_proofs(
    client, textile_dpp_data, session_factory
):
    from datetime import UTC, datetime
    from uuid import UUID

    from opendpp.anchor import canonical_snapshot_hash
    from opendpp.models import AnchorProof, Supplier, VerifiableCredential
    from opendpp.vc import keypair_from_seed

    _, _payload, draft = await make_draft(client, textile_dpp_data)
    rid = draft["id"]
    await client.post(f"/api/dpp/{rid}/publish", json={"expected_revision": 1})
    keys = keypair_from_seed("lifecycle-version-test")
    async with session_factory() as session:
        supplier = Supplier(
            name="Version test supplier", did=keys.did, public_key_bytes=keys.public_key_bytes
        )
        session.add(supplier)
        await session.flush()
        session.add(
            VerifiableCredential(
                dpp_record_id=UUID(rid),
                supplier_id=supplier.id,
                attestation_type="VersionTest",
                subject_id="urn:test:version-one",
                jwt="stored-original-jwt",
                body={"original": True},
            )
        )
        session.add(
            AnchorProof(
                dpp_record_id=UUID(rid),
                chain="test",
                snapshot_hash=canonical_snapshot_hash(textile_dpp_data),
                tx_hash="0xtest-original-version",
                block_number=12,
                anchored_at=datetime.now(UTC),
            )
        )
        await session.commit()
    revision = (await client.post(f"/api/dpp/{rid}/revisions")).json()
    await client.post(f"/api/dpp/{revision['id']}/publish", json={"expected_revision": 1})
    credentials = (await client.get(f"/api/vc/dpp/{rid}")).json()
    proofs = (await client.get(f"/api/anchor/{rid}/proof")).json()
    assert credentials[0]["jwt"] == "stored-original-jwt"
    assert proofs[0]["tx_hash"] == "0xtest-original-version"
    assert (await client.get(f"/api/vc/dpp/{revision['id']}")).json() == []
    assert (await client.get(f"/api/anchor/{revision['id']}/proof")).json() == []
