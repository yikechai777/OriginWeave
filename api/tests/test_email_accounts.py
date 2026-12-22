from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from opendpp.auth import COOKIE, current_user, hash_password, verify_password
from opendpp.config import get_settings
from opendpp.main import app
from opendpp.models.operations import AuditEvent, EmailChallenge, LoginSession, User


def headers():
    return {"Origin": get_settings().cors_origins[0]}


async def register(client, mail_codes):
    app.dependency_overrides.pop(current_user, None)
    response = await client.post(
        "/api/auth/register",
        headers=headers(),
        json={
            "username": "NewMember",
            "email": "Member@example.com",
            "password": "member-password-123",
        },
    )
    assert response.status_code == 202, response.text
    assert "set-cookie" not in response.headers
    return {"challenge_id": response.json()["challenge_id"], "code": mail_codes[-1][1]}


async def activate(client, payload):
    return await client.post(
        "/api/auth/email/verify",
        headers=headers(),
        json={**payload, "password": "member-password-123"},
    )


async def cooldown(session_factory):
    async with session_factory() as session:
        await session.execute(
            update(AuditEvent)
            .where(AuditEvent.action == "mail_attempt")
            .values(created_at=datetime.now(UTC) - timedelta(minutes=2))
        )
        await session.commit()


async def test_register_verify_single_use_and_email_login(client, session_factory, mail_codes):
    payload = await register(client, mail_codes)
    assert (await client.get("/api/auth/me")).status_code == 401
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "NewMember"))
        assert not user.active and not user.email_verified
        assert (await session.get(EmailChallenge, payload["challenge_id"])).code_hash != payload[
            "code"
        ]
    result = await activate(client, payload)
    assert result.status_code == 200
    assert result.json()["email_verified"] and result.json()["role"] == "member"
    assert "HttpOnly" in result.headers["set-cookie"]
    assert (await activate(client, payload)).status_code == 400
    await client.post("/api/auth/logout", headers=headers())
    assert (
        await client.post(
            "/api/auth/login",
            headers=headers(),
            json={"username": "Member@example.com", "password": "member-password-123"},
        )
    ).status_code == 200


async def test_wrong_code_limit_expiry_and_resend(client, session_factory, mail_codes):
    payload = await register(client, mail_codes)
    wrong = "00000000" if payload["code"] != "00000000" else "00000001"
    for _ in range(5):
        assert (await activate(client, {**payload, "code": wrong})).status_code == 400
    assert (await activate(client, payload)).status_code == 400
    assert (
        await client.post(
            "/api/auth/email/resend", headers=headers(), json={"email": "Member@example.com"}
        )
    ).status_code == 429
    await cooldown(session_factory)
    result = await client.post(
        "/api/auth/email/resend", headers=headers(), json={"email": "Member@example.com"}
    )
    assert result.status_code == 202
    payload = {"challenge_id": result.json()["challenge_id"], "code": mail_codes[-1][1]}
    async with session_factory() as session:
        await session.execute(
            update(EmailChallenge)
            .where(EmailChallenge.id == payload["challenge_id"])
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()
    assert (await activate(client, payload)).status_code == 400


async def test_reset_revokes_sessions_and_all_codes(client, session_factory, mail_codes):
    payload = await register(client, mail_codes)
    await activate(client, payload)
    token = client.cookies.get(COOKIE)
    await cooldown(session_factory)
    result = await client.post(
        "/api/auth/password/forgot", headers=headers(), json={"email": "Member@example.com"}
    )
    assert result.status_code == 202
    payload = {
        "challenge_id": result.json()["challenge_id"],
        "code": mail_codes[-1][1],
        "password": "new-password-123456",
    }
    assert (
        await client.post("/api/auth/password/reset", headers=headers(), json=payload)
    ).status_code == 200
    assert (
        await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE}={token}"})
    ).status_code == 401
    assert (
        await client.post("/api/auth/password/reset", headers=headers(), json=payload)
    ).status_code == 400
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "NewMember"))
        assert verify_password(payload["password"], user.password_hash)
        assert not list(await session.scalars(select(LoginSession)))


async def test_legacy_binding_reauthentication_and_write_gate(client, session_factory, mail_codes):
    app.dependency_overrides.pop(current_user)
    async with session_factory() as session:
        session.add(
            User(
                username="legacy",
                role="member",
                active=True,
                password_hash=hash_password("legacy-password-123"),
            )
        )
        await session.commit()
    assert (
        await client.post(
            "/api/auth/login",
            headers=headers(),
            json={"username": "legacy", "password": "legacy-password-123"},
        )
    ).status_code == 200
    assert (
        await client.post(
            "/api/products", headers=headers(), json={"gtin": "12345678", "name": "Blocked"}
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/auth/email/bind",
            headers=headers(),
            json={"email": "legacy@example.com", "password": "wrong"},
        )
    ).status_code == 401
    await cooldown(session_factory)
    result = await client.post(
        "/api/auth/email/bind",
        headers=headers(),
        json={"email": "legacy@example.com", "password": "legacy-password-123"},
    )
    assert result.status_code == 202
    assert (
        await activate(
            client, {"challenge_id": result.json()["challenge_id"], "code": mail_codes[-1][1]}
        )
    ).status_code == 200
    assert (
        await client.post(
            "/api/products", headers=headers(), json={"gtin": "12345678", "name": "Allowed"}
        )
    ).status_code == 201


async def test_input_origin_unknown_recovery_and_delivery_failure(
    client, session_factory, mail_codes, monkeypatch
):
    from fastapi import HTTPException

    from opendpp import email_accounts

    app.dependency_overrides.pop(current_user)
    payload = {"username": "New", "email": "new@example.com", "password": "new-password-123"}
    assert (
        await client.post(
            "/api/auth/register", headers={"Origin": "https://evil.example"}, json=payload
        )
    ).status_code == 403
    for extra in (
        {"role": "admin"},
        {"email": "invalid"},
        {"password": "short"},
        {"username": " New "},
    ):
        assert (
            await client.post("/api/auth/register", headers=headers(), json={**payload, **extra})
        ).status_code == 422
    result = await client.post(
        "/api/auth/password/forgot", headers=headers(), json={"email": "missing@example.com"}
    )
    assert result.status_code == 202 and not mail_codes
    assert (
        await client.post(
            "/api/auth/password/reset",
            headers=headers(),
            json={
                "challenge_id": result.json()["challenge_id"],
                "code": "00000000",
                "password": "new-password-123",
            },
        )
    ).status_code == 400

    def fail(*args):
        raise HTTPException(503, "Delivery failed")

    monkeypatch.setattr(email_accounts, "send_code", fail)
    assert (
        await client.post("/api/auth/register", headers=headers(), json=payload)
    ).status_code == 503
    async with session_factory() as session:
        assert await session.scalar(select(User).where(User.username == "New")) is None


async def test_disabled_pending_account_cannot_be_reactivated(
    client, session_factory, mail_codes, monkeypatch
):
    from argparse import Namespace

    from opendpp import admin

    payload = await register(client, mail_codes)
    monkeypatch.setattr(admin, "SessionLocal", session_factory)
    await admin.run(Namespace(command="disable", username="NewMember"))
    assert (await activate(client, payload)).status_code == 400
    await cooldown(session_factory)
    count = len(mail_codes)
    result = await client.post(
        "/api/auth/email/resend", headers=headers(), json={"email": "Member@example.com"}
    )
    assert result.status_code == 202 and len(mail_codes) == count
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "NewMember"))
        assert not user.active and not user.registration_pending


async def test_hourly_email_limit_and_binding_unique_email(client, session_factory, mail_codes):
    app.dependency_overrides.pop(current_user)
    for _ in range(5):
        assert (
            await client.post(
                "/api/auth/password/forgot",
                headers=headers(),
                json={"email": "missing@example.com"},
            )
        ).status_code == 202
        await cooldown(session_factory)
    assert (
        await client.post(
            "/api/auth/password/forgot", headers=headers(), json={"email": "missing@example.com"}
        )
    ).status_code == 429
    await client.post(
        "/api/auth/login",
        headers=headers(),
        json={"username": "test-admin", "password": "test-password-123"},
    )
    assert (
        await client.post(
            "/api/auth/email/bind",
            headers=headers(),
            json={"email": "another@example.com", "password": "test-password-123"},
        )
    ).status_code == 409


async def test_registration_verification_sets_owners_password(client, session_factory, mail_codes):
    payload = await register(client, mail_codes)
    result = await client.post("/api/auth/email/verify", headers=headers(), json=payload)
    assert result.status_code == 422
    result = await client.post(
        "/api/auth/email/verify",
        headers=headers(),
        json={**payload, "password": "owner-chosen-password-456"},
    )
    assert result.status_code == 200
    await client.post("/api/auth/logout", headers=headers())
    assert (
        await client.post(
            "/api/auth/login",
            headers=headers(),
            json={"username": "Member@example.com", "password": "member-password-123"},
        )
    ).status_code == 401
    assert (
        await client.post(
            "/api/auth/login",
            headers=headers(),
            json={"username": "Member@EXAMPLE.COM", "password": "owner-chosen-password-456"},
        )
    ).status_code == 200
