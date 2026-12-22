from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select

from opendpp import email_accounts, email_worker
from opendpp.config import get_settings
from opendpp.email_accounts import build_code_message, issue_code, mail_cipher
from opendpp.models.email_delivery import EmailDelivery
from opendpp.models.operations import EmailChallenge, User


async def enqueue(session_factory, monkeypatch, mail_codes):
    monkeypatch.setattr(get_settings(), "email_delivery_mode", "queued")
    async with session_factory() as session:
        user = User(username="queue-user", password_hash="unused", role="member", active=False, registration_pending=True, email="queue@example.com", email_verified=False)
        session.add(user)
        await session.commit()
        result = await issue_code(session, user.email, "register", user.id)
        row = await session.scalar(select(EmailDelivery))
        return result, row.id


async def test_atomic_encrypted_queue_and_success(session_factory, monkeypatch, mail_codes):
    result, identifier = await enqueue(session_factory, monkeypatch, mail_codes)
    assert not mail_codes
    sent = []
    monkeypatch.setattr(email_worker, "send_code", lambda *args: sent.append(args))
    async with session_factory() as session:
        row = await session.get(EmailDelivery, identifier)
        code = mail_cipher().decrypt(row.encrypted_code).decode()
        assert code.encode() not in row.encrypted_code
        assert (await session.get(EmailChallenge, result["challenge_id"])).code_hash != code
        assert await email_worker.process_delivery(session)
        assert row.status == "sent" and row.attempts == 1 and row.encrypted_code is None
        assert sent[0] == ("queue@example.com", code, "register")
        assert not await email_worker.process_delivery(session)


async def test_retry_backoff_and_terminal_cleanup(session_factory, monkeypatch, mail_codes):
    _, identifier = await enqueue(session_factory, monkeypatch, mail_codes)
    def fail(*args):
        raise HTTPException(503, "private SMTP response")
    monkeypatch.setattr(email_worker, "send_code", fail)
    monkeypatch.setattr(get_settings(), "email_max_delivery_attempts", 2)
    async with session_factory() as session:
        await email_worker.process_delivery(session)
        row = await session.get(EmailDelivery, identifier)
        assert row.status == "retrying" and row.error == "smtp_handoff_failed"
        assert row.encrypted_code
        assert not await email_worker.process_delivery(session)
        row.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
        await email_worker.process_delivery(session)
        assert row.status == "failed" and row.attempts == 2 and row.encrypted_code is None


async def test_expired_and_replaced_codes_cancel_without_smtp(session_factory, monkeypatch, mail_codes):
    result, identifier = await enqueue(session_factory, monkeypatch, mail_codes)
    def must_not_send(*args):
        raise AssertionError("Expired code must not be sent")
    monkeypatch.setattr(email_worker, "send_code", must_not_send)
    async with session_factory() as session:
        challenge = await session.get(EmailChallenge, result["challenge_id"])
        await issue_code(session, challenge.email, "register", challenge.user_id)
        assert await email_worker.process_delivery(session)
        row = await session.get(EmailDelivery, identifier)
        assert row.status == "cancelled" and row.encrypted_code is None
        newest = await session.scalar(select(EmailChallenge).where(EmailChallenge.consumed.is_(False)))
        newest.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
        assert await email_worker.process_delivery(session)
        assert not await email_worker.process_delivery(session)


async def test_unknown_recovery_never_queues(session_factory, monkeypatch, mail_codes):
    monkeypatch.setattr(get_settings(), "email_delivery_mode", "queued")
    async with session_factory() as session:
        result = await issue_code(session, "missing@example.com", "reset")
        assert result["retry_after_seconds"] == 60 and "expires_at" in result
        assert await session.scalar(select(EmailDelivery)) is None


async def test_queue_rollback_preserves_no_orphan_codes(session_factory, monkeypatch, mail_codes):
    monkeypatch.setattr(get_settings(), "email_delivery_mode", "queued")
    monkeypatch.setattr(email_accounts, "mail_cipher", lambda: (_ for _ in ()).throw(HTTPException(503, "key unavailable")))
    async with session_factory() as session:
        user = User(username="rollback", password_hash="unused", role="member", active=False)
        session.add(user)
        await session.flush()
        try:
            await issue_code(session, "test@example.com", "register", user.id)
        except HTTPException:
            await session.rollback()
    async with session_factory() as session:
        assert await session.scalar(select(EmailChallenge)) is None
        assert await session.scalar(select(EmailDelivery)) is None
        assert await session.scalar(select(User)) is None


async def test_public_config_and_admin_status_do_not_expose_secrets(client, monkeypatch, mail_codes):
    monkeypatch.setattr(get_settings(), "email_test_mode", True)
    monkeypatch.setattr(get_settings(), "smtp_host", "mailpit")
    config = await client.get("/api/auth/email/config")
    assert config.json()["mode"] == "internal_test"
    assert "no-store" in config.headers["cache-control"]
    response = await client.get("/api/operations/email-status")
    assert response.status_code == 200
    assert "smtp_host" not in response.json()
    from opendpp.auth import current_user
    from opendpp.main import app
    app.dependency_overrides.pop(current_user)
    assert (await client.get("/api/operations/email-status")).status_code == 401


def test_multipart_template_and_plain_smtp_rejection(monkeypatch, mail_codes):
    monkeypatch.setattr(get_settings(), "email_test_mode", True)
    message = build_code_message("member@example.com", "12345678", "reset")
    assert message.is_multipart()
    assert "12345678" in message.get_body(preferencelist=("plain",)).get_content()
    assert "OriginWeave" in message.get_body(preferencelist=("html",)).get_content()
    monkeypatch.setattr(get_settings(), "email_test_mode", False)
    monkeypatch.setattr(get_settings(), "smtp_starttls", False)
    monkeypatch.setattr(get_settings(), "smtp_ssl", False)
    assert not email_accounts.email_configuration()["configured"]
