import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from opendpp.auth import COOKIE, current_user, hash_password, verify_password
from opendpp.config import get_settings
from opendpp.main import app
from opendpp.models.operations import AuditEvent, EmailChallenge, LoginSession, User


def origin():
    return {"Origin": get_settings().cors_origins[0]}


async def login(client, agent="Browser A"):
    app.dependency_overrides.pop(current_user, None)
    result = await client.post(
        "/api/auth/login",
        headers={**origin(), "User-Agent": agent},
        json={"username": "test-admin", "password": "test-password-123"},
    )
    assert result.status_code == 200, result.text
    return client.cookies.get(COOKIE)


async def test_session_list_privacy_current_and_no_store(client, session_factory):
    first = await login(client, "Browser A")
    second = await login(client, "Browser B" + "x" * 400)
    async with session_factory() as session:
        user_id = await session.scalar(select(User.id).where(User.username == "test-admin"))
        session.add(
            LoginSession(
                token_hash="expired",
                user_id=user_id,
                expires_at=datetime.now(UTC) - timedelta(seconds=1),
            )
        )
        await session.commit()
    response = await client.get("/api/auth/sessions")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    items = response.json()["items"]
    assert len(items) == 2
    assert sum(item["is_current"] for item in items) == 1
    assert set(items[0]) == {"id", "created_at", "expires_at", "is_current", "user_agent"}
    assert max(len(item["user_agent"]) for item in items) == 256
    body = response.text
    for token in (first, second):
        assert token not in body and hashlib.sha256(token.encode()).hexdigest() not in body
    assert len({item["id"] for item in items}) == 2


async def test_revoke_single_others_and_current_cookie(client):
    first = await login(client)
    second = await login(client)
    items = (await client.get("/api/auth/sessions")).json()["items"]
    other = next(row for row in items if not row["is_current"])
    response = await client.delete("/api/auth/sessions/" + other["id"], headers=origin())
    assert response.json() == {"ok": True, "signed_out": False}
    assert (
        await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE}={first}"})
    ).status_code == 401
    await login(client)
    response = await client.post("/api/auth/sessions/revoke-others", headers=origin())
    assert response.json() == {"ok": True, "revoked": 1}
    assert (
        await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE}={second}"})
    ).status_code == 401
    current = (await client.get("/api/auth/sessions")).json()["items"][0]
    response = await client.delete("/api/auth/sessions/" + current["id"], headers=origin())
    assert response.json() == {"ok": True, "signed_out": True}
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_session_authorization_origin_and_no_store_errors(client, session_factory):
    await login(client)
    async with session_factory() as session:
        user = User(
            username="other",
            password_hash=hash_password("other-password-123"),
            role="member",
            active=True,
        )
        session.add(user)
        await session.flush()
        other = LoginSession(
            token_hash="other-secret-token-hash",
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        session.add(other)
        await session.commit()
        identifier = other.id
    assert (
        await client.delete(f"/api/auth/sessions/{identifier}", headers=origin())
    ).status_code == 404
    assert str(identifier) not in (await client.get("/api/auth/sessions")).text
    result = await client.delete(
        f"/api/auth/sessions/{identifier}", headers={"Origin": "https://evil.example"}
    )
    assert result.status_code == 403 and result.headers["cache-control"] == "no-store"
    assert (await client.post("/api/auth/sessions/revoke-others")).status_code == 403
    result = await client.delete("/api/auth/sessions/not-a-uuid", headers=origin())
    assert result.status_code == 422 and result.headers["cache-control"] == "no-store"
    async with session_factory() as session:
        assert await session.get(LoginSession, "other-secret-token-hash")


async def test_password_change_rotates_all_sessions_and_invalidates_codes(client, session_factory):
    first = await login(client)
    second = await login(client)
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "test-admin"))
        challenge = EmailChallenge(
            id="reset-pending",
            user_id=user.id,
            email=user.email,
            purpose="reset",
            code_hash="testhash",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        session.add(challenge)
        await session.commit()
    payload = {"current_password": "test-password-123", "new_password": "new-strong-password-456"}
    response = await client.post("/api/auth/password/change", headers=origin(), json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["username"] == "test-admin"
    new_token = client.cookies.get(COOKIE)
    assert new_token not in (first, second)
    for old in (first, second):
        assert (
            await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE}={old}"})
        ).status_code == 401
    assert (await client.get("/api/auth/me")).status_code == 200
    sessions = (await client.get("/api/auth/sessions")).json()["items"]
    assert len(sessions) == 1 and sessions[0]["is_current"]
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "test-admin"))
        assert verify_password(payload["new_password"], user.password_hash)
        assert (await session.get(EmailChallenge, "reset-pending")).consumed
        assert await session.scalar(
            select(AuditEvent.id).where(
                AuditEvent.action == "password_changed", AuditEvent.actor_id == user.id
            )
        )
    assert (
        await client.post(
            "/api/auth/login",
            headers=origin(),
            json={"username": "test-admin", "password": "test-password-123"},
        )
    ).status_code == 401


async def test_password_errors_and_disabled_account_never_reenabled(client, session_factory):
    await login(client)
    for payload, status in [
        ({"current_password": "wrong", "new_password": "another-password-123"}, 401),
        ({"current_password": "test-password-123", "new_password": "test-password-123"}, 422),
        ({"current_password": "test-password-123", "new_password": "short"}, 422),
    ]:
        response = await client.post("/api/auth/password/change", headers=origin(), json=payload)
        assert response.status_code == status and response.headers["cache-control"] == "no-store"
    async with session_factory() as session:
        await session.execute(
            update(User).where(User.username == "test-admin").values(active=False)
        )
        await session.commit()
    response = await client.post(
        "/api/auth/password/change",
        headers=origin(),
        json={"current_password": "test-password-123", "new_password": "another-password-123"},
    )
    assert response.status_code == 401
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "test-admin"))
        assert not user.active and verify_password("test-password-123", user.password_hash)


async def test_inflight_login_cannot_restore_disabled_account_or_old_password(
    client, session_factory, monkeypatch
):
    from opendpp import auth

    app.dependency_overrides.pop(current_user, None)
    real_threadpool = auth.run_in_threadpool

    async def change_during_verification(function, *args):
        result = await real_threadpool(function, *args)
        if function is auth.verify_password:
            async with session_factory() as session:
                await session.execute(
                    update(User)
                    .where(User.username == "test-admin")
                    .values(password_hash=hash_password("replaced-password-789"))
                )
                await session.commit()
        return result

    monkeypatch.setattr(auth, "run_in_threadpool", change_during_verification)
    response = await client.post(
        "/api/auth/login",
        headers=origin(),
        json={"username": "test-admin", "password": "test-password-123"},
    )
    assert response.status_code == 401
    assert "set-cookie" not in response.headers
    async with session_factory() as session:
        assert not list(await session.scalars(select(LoginSession)))

    async def disable_during_verification(function, *args):
        result = await real_threadpool(function, *args)
        if function is auth.verify_password:
            async with session_factory() as session:
                await session.execute(
                    update(User).where(User.username == "test-admin").values(active=False)
                )
                await session.commit()
        return result

    monkeypatch.setattr(auth, "run_in_threadpool", disable_during_verification)
    response = await client.post(
        "/api/auth/login",
        headers=origin(),
        json={"username": "test-admin", "password": "replaced-password-789"},
    )
    assert response.status_code == 401
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "test-admin"))
        assert not user.active and not list(await session.scalars(select(LoginSession)))


async def test_stale_dependency_does_not_allow_password_change_after_disable(
    client, session_factory
):
    await login(client)
    async with session_factory() as session:
        stale_user = await session.scalar(select(User).where(User.username == "test-admin"))
    async with session_factory() as session:
        await session.execute(update(User).where(User.id == stale_user.id).values(active=False))
        await session.commit()
    app.dependency_overrides[current_user] = lambda: stale_user
    response = await client.post(
        "/api/auth/password/change",
        headers=origin(),
        json={"current_password": "test-password-123", "new_password": "another-password-789"},
    )
    assert response.status_code == 401
    async with session_factory() as session:
        user = await session.get(User, stale_user.id)
        assert not user.active and verify_password("test-password-123", user.password_hash)


async def test_password_change_failures_are_limited_and_audited(client, session_factory):
    await login(client)
    for _ in range(10):
        response = await client.post(
            "/api/auth/password/change",
            headers=origin(),
            json={"current_password": "incorrect", "new_password": "another-password-789"},
        )
        assert response.status_code == 401
    response = await client.post(
        "/api/auth/password/change",
        headers=origin(),
        json={"current_password": "test-password-123", "new_password": "another-password-789"},
    )
    assert response.status_code == 429
    async with session_factory() as session:
        assert (
            len(
                list(
                    await session.scalars(
                        select(AuditEvent.id).where(AuditEvent.action == "password_change_failed")
                    )
                )
            )
            == 10
        )
