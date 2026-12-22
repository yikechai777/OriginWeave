from uuid import uuid4

from sqlalchemy import select

from opendpp.auth import current_user, hash_password
from opendpp.config import get_settings
from opendpp.main import app
from opendpp.models import Supplier
from opendpp.models.operations import AuditEvent, LoginSession, SupplierGrant, User
from opendpp.vc import keypair_from_seed


async def test_login_csrf_logout_and_protected_writes(client, session_factory):
    app.dependency_overrides.pop(current_user)
    assert (
        await client.post("/api/products", json={"gtin": "12345678", "name": "Private"})
    ).status_code == 401
    assert (
        await client.post(
            "/api/vc/issue",
            json={"supplier_id": str(uuid4()), "dpp_record_id": str(uuid4()), "claim": {"x": 1}},
        )
    ).status_code == 401
    origin = get_settings().cors_origins[0]
    credentials = {"username": "test-admin", "password": "test-password-123"}
    assert (
        await client.post(
            "/api/auth/login", json=credentials, headers={"Origin": "https://evil.example"}
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/auth/login", json={**credentials, "password": "wrong"}, headers={"Origin": origin}
        )
    ).status_code == 401
    response = await client.post("/api/auth/login", json=credentials, headers={"Origin": origin})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert (await client.get("/api/auth/me")).json()["role"] == "admin"
    assert (
        await client.post("/api/products", json={"gtin": "12345678", "name": "Product"})
    ).status_code == 403
    assert (
        await client.post(
            "/api/products",
            json={"gtin": "12345678", "name": "Product"},
            headers={"Origin": origin},
        )
    ).status_code == 201
    events = (await client.get("/api/audit")).json()["items"]
    assert any(
        row["actor"] == "test-admin" and row["action"] == "product_created" for row in events
    )
    assert (await client.post("/api/auth/logout", headers={"Origin": origin})).status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 401
    async with session_factory() as session:
        assert not list(await session.scalars(select(LoginSession)))


async def test_issuer_scoped_to_granted_suppliers(client, session_factory):
    keys = keypair_from_seed("security-test")
    async with session_factory() as session:
        issuer = User(
            username="issuer",
            password_hash=hash_password("issuer-password-123"),
            role="issuer",
            email="issuer@example.com",
            email_verified=True,
        )
        supplier = Supplier(
            name="Allowed",
            did=keys.did,
            public_key_bytes=keys.public_key_bytes,
            verification_status="approved",
        )
        other_keys = keypair_from_seed("other")
        other = Supplier(
            name="Other",
            did=other_keys.did,
            public_key_bytes=other_keys.public_key_bytes,
            verification_status="approved",
        )
        session.add_all([issuer, supplier, other])
        await session.flush()
        session.add(SupplierGrant(user_id=issuer.id, supplier_id=supplier.id))
        await session.commit()
    app.dependency_overrides[current_user] = lambda: issuer
    suppliers = (await client.get("/api/vc/suppliers")).json()
    assert [row["id"] for row in suppliers] == [str(supplier.id)]
    assert (
        await client.post("/api/products", json={"gtin": "12345678", "name": "No"})
    ).status_code == 403
    assert (await client.post("/api/anchor/" + str(uuid4()))).status_code == 403
    assert (
        await client.post(
            "/api/vc/issue",
            json={"supplier_id": str(other.id), "dpp_record_id": str(uuid4()), "claim": {"x": 1}},
        )
    ).status_code == 403


async def test_login_failures_are_throttled(client):
    app.dependency_overrides.pop(current_user)
    for _ in range(10):
        response = await client.post(
            "/api/auth/login",
            headers={"Origin": get_settings().cors_origins[0]},
            json={"username": "test-admin", "password": "wrong"},
        )
        assert response.status_code == 401
    assert (
        await client.post(
            "/api/auth/login",
            headers={"Origin": get_settings().cors_origins[0]},
            json={"username": "test-admin", "password": "test-password-123"},
        )
    ).status_code == 429


async def test_account_provisioning_revocation_and_disable(session_factory, monkeypatch):
    from argparse import Namespace

    from opendpp import admin

    monkeypatch.setattr(admin, "SessionLocal", session_factory)
    monkeypatch.setattr("builtins.input", lambda: "new-account-password-123")
    await admin.run(Namespace(command="user", username="managed", role="issuer", stdin=True))
    keys = keypair_from_seed("managed-supplier")
    async with session_factory() as session:
        supplier = Supplier(name="Managed", did=keys.did, public_key_bytes=keys.public_key_bytes)
        session.add(supplier)
        await session.commit()
        supplier_id = supplier.id
    await admin.run(Namespace(command="grant", username="managed", supplier=str(supplier_id)))
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "managed"))
        assert await session.get(SupplierGrant, (user.id, supplier_id))
    await admin.run(Namespace(command="revoke", username="managed", supplier=str(supplier_id)))
    await admin.run(Namespace(command="disable", username="managed"))
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "managed"))
        assert user.active is False
        assert not await session.get(SupplierGrant, (user.id, supplier_id))
        actions = list(
            await session.scalars(
                select(AuditEvent.action).where(AuditEvent.actor_name == "admin-cli")
            )
        )
        assert set(actions) == {
            "account_provisioned",
            "supplier_grant",
            "supplier_revoke",
            "account_disabled",
        }


async def test_member_can_write_only_owned_products(client, textile_dpp_data, mail_codes):
    other = (
        await client.post("/api/products", json={"gtin": "12345678", "name": "Other product"})
    ).json()
    app.dependency_overrides.pop(current_user)
    headers = {"Origin": get_settings().cors_origins[0]}
    registered = await client.post(
        "/api/auth/register",
        json={"username": "owner", "email": "owner@example.com", "password": "owner-password-123"},
        headers=headers,
    )
    assert registered.status_code == 202
    verified = await client.post(
        "/api/auth/email/verify",
        json={
            "challenge_id": registered.json()["challenge_id"],
            "code": mail_codes[-1][1],
            "password": "owner-password-123",
        },
        headers=headers,
    )
    assert verified.status_code == 200
    own = await client.post(
        "/api/products",
        json={"gtin": textile_dpp_data["identification"]["gtin"], "name": "My product"},
        headers=headers,
    )
    assert own.status_code == 201
    payload = {
        "product_id": own.json()["id"],
        "lot": textile_dpp_data["identification"]["lot"],
        "data": textile_dpp_data,
        "status": "draft",
    }
    saved = await client.post("/api/dpp", json=payload, headers=headers)
    assert saved.status_code == 201
    assert (
        await client.post(
            f"/api/dpp/{saved.json()['id']}/publish", json={"expected_revision": 1}, headers=headers
        )
    ).status_code == 403
    assert (
        await client.post("/api/dpp", json={**payload, "product_id": other["id"]}, headers=headers)
    ).status_code == 403
    own_list = await client.get("/api/products/mine")
    assert [row["id"] for row in own_list.json()] == [own.json()["id"]]
    assert (
        await client.post("/api/anchor/" + saved.json()["id"], headers=headers)
    ).status_code == 403
    assert (
        await client.post(
            "/api/vc/issue",
            json={
                "supplier_id": str(uuid4()),
                "dpp_record_id": saved.json()["id"],
                "claim": {"material": "Cotton"},
            },
            headers=headers,
        )
    ).status_code == 403
