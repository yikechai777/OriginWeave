import base64
import hashlib
import hmac
import html
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.config import get_settings
from opendpp.models.email_delivery import EmailDelivery
from opendpp.models.operations import AuditEvent, EmailChallenge


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr

    @field_validator("email")
    @classmethod
    def ascii_email(cls, value):
        # Preserve the local part exactly; domain comparison follows DNS casing.
        local, domain = str(value).rsplit("@", 1)
        if not local.isascii():
            raise ValueError("International local parts are not supported by this mail service")
        return local + "@" + domain.lower()


class CodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_id: str = Field(min_length=1, max_length=64)
    code: str = Field(pattern=r"^[0-9]{8}$")
    password: str | None = Field(default=None, min_length=12, max_length=1024)


class ResetRequest(CodeRequest):
    password: str = Field(min_length=12, max_length=1024)


class BindRequest(EmailRequest):
    password: str = Field(min_length=1, max_length=1024)


def require_origin(request: Request):
    if request.headers.get("origin") not in get_settings().cors_origins:
        raise HTTPException(403, "Request origin is not allowed")


def digest_code(challenge_id: str, code: str) -> str:
    settings = get_settings()
    try:
        key = Path(settings.auth_code_secret_file).read_bytes()
        if len(key) < 32:
            raise ValueError("short key")
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Email verification is not configured") from exc
    return hmac.new(key, (challenge_id + ":" + code).encode(), hashlib.sha256).hexdigest()


def mail_cipher():
    settings = get_settings()
    try:
        key = Path(settings.auth_code_secret_file).read_bytes()
        if len(key) < 32:
            raise ValueError
    except (OSError, ValueError):
        raise HTTPException(503, "Email verification is not configured") from None
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"originweave-email-outbox-v1:" + key).digest()))


def email_configuration():
    settings = get_settings()
    ready = bool(settings.smtp_host) and (settings.email_test_mode or settings.smtp_ssl or settings.smtp_starttls)
    if settings.smtp_username:
        try:
            ready = ready and bool(Path(settings.smtp_password_file).read_text().strip())
        except (OSError, UnicodeError):
            ready = False
    try:
        mail_cipher()
    except HTTPException:
        ready = False
    return {
        "mode": "internal_test" if settings.email_test_mode else "external_smtp",
        "configured": ready,
        "queued": settings.email_delivery_mode == "queued",
    }


def build_code_message(email: str, code: str, purpose: str):
    settings = get_settings()
    title = {"reset": "Reset your password", "register": "Verify your email", "bind": "Verify your email", "delivery_test": "Email delivery check"}[purpose]
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = email
    message["Subject"] = "OriginWeave: " + title
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain="originweave.invalid")
    message["Auto-Submitted"] = "auto-generated"
    message["X-Auto-Response-Suppress"] = "All"
    message.set_content(
        f"Your OriginWeave verification code is {code}.\n\nIt expires in 10 minutes and can only be used once. If you did not request this, ignore this message."
    )
    test_notice = "<p>This message was sent to an internal test mailbox. External email delivery is not enabled.</p>" if settings.email_test_mode else ""
    message.add_alternative(f'''<!doctype html><html lang="en"><body style="margin:0;background:#f5f2eb;color:#203b2c;font-family:Arial,sans-serif"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:36px 16px"><table role="presentation" width="100%" style="max-width:560px;background:#fffefa;border:1px solid #dad5ca;border-radius:16px"><tr><td style="padding:36px"><div style="font-family:Georgia,serif;font-size:28px">OriginWeave</div><p style="color:#69756a;font-size:12px">Product identity, made transparent.</p><h1 style="font-family:Georgia,serif;font-size:30px;font-weight:normal">{html.escape(title)}</h1><p>Use this one-time code to continue:</p><div style="background:#eff3ed;padding:20px;text-align:center;font-size:32px;letter-spacing:6px;font-weight:bold">{html.escape(code)}</div><p style="font-size:14px;line-height:1.7">Expires in 10 minutes. Only the newest code works. Never share this code. OriginWeave will never ask for it by phone or chat.</p><p style="font-size:12px;color:#69756a">If you did not request this email, you can ignore it.</p>{test_notice}</td></tr></table></td></tr></table></body></html>''', subtype="html")
    return message


def send_code(email: str, code: str, purpose: str):
    settings = get_settings()
    if not email_configuration()["configured"]:
        raise HTTPException(503, "Email delivery is not configured")
    message = build_code_message(email, code, purpose)
    try:
        connection = (
            smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=10,
                context=ssl.create_default_context(),
            )
            if settings.smtp_ssl
            else smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
        )
        with connection as smtp:
            if settings.smtp_starttls and not settings.smtp_ssl:
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                password = Path(settings.smtp_password_file).read_text().strip()
                smtp.login(settings.smtp_username, password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise HTTPException(503, "Email could not be delivered. Please try again later") from exc


async def mail_limit(session: AsyncSession, request: Request, email: str):
    require_origin(request)
    peer = request.client.host if request.client else "unknown"
    now = datetime.now(UTC)
    if session.bind.dialect.name == "postgresql":
        # Serialize counters for the address and source across API replicas.
        for limiter_key in sorted(("email:global", "email:" + email, "ip:" + peer)):
            lock_key = int.from_bytes(
                hashlib.sha256(limiter_key.encode()).digest()[:8], "big", signed=True
            )
            await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
    for cutoff, maximum in ((now - timedelta(hours=1), get_settings().email_global_requests_per_hour), (now.replace(hour=0, minute=0, second=0, microsecond=0), get_settings().email_global_requests_per_day)):
        count = await session.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "mail_attempt", AuditEvent.created_at >= cutoff))
        if count >= maximum:
            raise HTTPException(429, "Email request limit reached. Try again later", headers={"Retry-After": "3600"})
    # Hash addresses in audit logs; never record codes or full email addresses.
    target = hashlib.sha256(email.encode()).hexdigest()
    for column, value, maximum in [
        (AuditEvent.actor_name, peer, 20),
        (AuditEvent.resource_id, target, 5),
    ]:
        count = await session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.action == "mail_attempt",
                column == value,
                AuditEvent.created_at >= now - timedelta(hours=1),
            )
        )
        if count >= maximum:
            raise HTTPException(429, "Too many email requests. Try again later", headers={"Retry-After": "3600"})
    recent = await session.scalar(
        select(AuditEvent.id).where(
            AuditEvent.action == "mail_attempt",
            AuditEvent.resource_id == target,
            AuditEvent.created_at >= now - timedelta(seconds=60),
        )
    )
    if recent:
        raise HTTPException(429, "Wait 60 seconds before requesting another code", headers={"Retry-After": "60"})
    session.add(AuditEvent(actor_name=peer, action="mail_attempt", resource_id=target, details={}))
    await session.commit()


async def issue_code(session: AsyncSession, email: str, purpose: str, user_id=None):
    identifier = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(100000000):08d}"
    code_hash = digest_code(identifier, code)
    # A new request invalidates older codes for the same address and purpose.
    await session.execute(
        update(EmailChallenge)
        .execution_options(synchronize_session=False)
        .where(
            EmailChallenge.email == email,
            EmailChallenge.purpose == purpose,
            EmailChallenge.consumed.is_(False),
        )
        .values(consumed=True)
    )
    challenge = EmailChallenge(
        id=identifier,
        user_id=user_id,
        email=email,
        purpose=purpose,
        code_hash=code_hash,
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    session.add(challenge)
    await session.flush()
    # Unknown-account recovery returns the same response without sending mail.
    if user_id:
        if get_settings().email_delivery_mode == "queued":
            session.add(EmailDelivery(challenge_id=identifier, encrypted_code=mail_cipher().encrypt(code.encode()), next_attempt_at=datetime.now(UTC)))
        elif get_settings().email_delivery_mode == "inline":
            await run_in_threadpool(send_code, email, code, purpose)
        else:
            raise HTTPException(503, "Email delivery mode is not configured")
    await session.commit()
    return {
        "challenge_id": identifier,
        "message": "If eligible, your verification email has been queued. It expires in 10 minutes." if get_settings().email_delivery_mode == "queued" else "If eligible, a verification code has been sent. It expires in 10 minutes.",
        "retry_after_seconds": 60,
        "expires_at": challenge.expires_at.isoformat(),
    }


async def consume_code(session: AsyncSession, payload: CodeRequest, purposes: tuple[str, ...]):
    challenge = await session.get(EmailChallenge, payload.challenge_id)
    now = datetime.now(UTC)
    if not challenge or challenge.purpose not in purposes:
        raise HTTPException(400, "Invalid or expired verification code")
    valid = hmac.compare_digest(challenge.code_hash, digest_code(challenge.id, payload.code))
    # Atomic conditional update prevents duplicate consumption across API processes.
    row = await session.execute(
        update(EmailChallenge)
        .execution_options(synchronize_session=False)
        .where(
            EmailChallenge.id == challenge.id,
            EmailChallenge.consumed.is_(False),
            EmailChallenge.attempts < 5,
            EmailChallenge.expires_at > now,
        )
        .values(attempts=EmailChallenge.attempts + 1, consumed=valid)
        .returning(EmailChallenge.id)
    )
    if not row.scalar_one_or_none() or not valid or not challenge.user_id:
        await session.commit()
        raise HTTPException(400, "Invalid or expired verification code")
    return challenge
