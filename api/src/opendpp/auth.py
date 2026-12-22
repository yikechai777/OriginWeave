import hashlib
import hmac
import secrets
import uuid
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.config import get_settings
from opendpp.db import get_session
from opendpp.email_accounts import (
    BindRequest,
    CodeRequest,
    EmailRequest,
    ResetRequest,
    consume_code,
    email_configuration,
    issue_code,
    mail_limit,
    require_origin,
)
from opendpp.models.operations import AuditEvent, EmailChallenge, LoginSession, SupplierGrant, User


class NoStoreAuthRoute(APIRoute):
    async def handle(self, scope, receive, send):
        async def no_store_send(message):
            if message["type"] == "http.response.start":
                message["headers"] = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() != b"cache-control"
                ] + [(b"cache-control", b"no-store")]
            await send(message)

        await super().handle(scope, receive, no_store_send)


router = APIRouter(prefix="/api/auth", tags=["auth"], route_class=NoStoreAuthRoute)
COOKIE = "originweave_session"


@router.get("/email/config")
async def email_config():
    return email_configuration()


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return salt + ":" + digest.hex()


def verify_password(password: str, encoded: str) -> bool:
    salt, _ = encoded.split(":")
    return hmac.compare_digest(hash_password(password, salt), encoded)


DUMMY_PASSWORD_HASH = hash_password("unused-password")


def audit(
    session: AsyncSession, user: User, action: str, resource: str, details: dict | None = None
):
    session.add(
        AuditEvent(
            actor_id=user.id,
            actor_name=user.username,
            action=action,
            resource_id=resource,
            details=details or {},
        )
    )


async def current_user(request: Request, session: AsyncSession = Depends(get_session)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Please sign in")
    login = await session.get(LoginSession, hashlib.sha256(token.encode()).hexdigest())
    if not login or login.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC):
        raise HTTPException(401, "Session expired. Please sign in")
    user = await session.get(User, login.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Account unavailable")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and request.headers.get("origin") not in get_settings().cors_origins
    ):
        raise HTTPException(403, "Request origin is not allowed")
    return user


async def operator(user: User = Depends(current_user)) -> User:
    if user.role not in ("admin", "operator"):
        raise HTTPException(403, "Operator role required")
    require_verified(user)
    return user


async def product_writer(user: User = Depends(current_user)) -> User:
    if user.role not in ("admin", "operator", "member"):
        raise HTTPException(403, "A product account is required")
    require_verified(user)
    return user


async def allowed_supplier(session: AsyncSession, user: User, supplier_id):
    require_verified(user)
    if user.role == "admin":
        return
    if user.role != "issuer" or not await session.get(SupplierGrant, (user.id, supplier_id)):
        raise HTTPException(403, "You are not authorized to sign for this supplier")


def require_verified(user: User):
    if not user.email_verified:
        raise HTTPException(403, "Verify your email before using this workspace")


def identity(user: User):
    return {
        "username": user.username,
        "role": user.role,
        "email": user.email,
        "email_verified": user.email_verified,
    }


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class RegisterRequest(LoginRequest, EmailRequest):
    username: str = Field(min_length=1, max_length=128)
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=12, max_length=1024)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        if (
            value != value.strip()
            or not value.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
        ):
            raise ValueError(
                "Username must not contain leading/trailing whitespace or control characters"
            )
        return value


async def start_session(
    session: AsyncSession,
    user: User,
    response: Response,
    request: Request,
    expected_password_hash: str | None = None,
):
    user = await session.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not user or not user.active:
        raise HTTPException(401, "Account unavailable")
    if expected_password_hash is not None and not hmac.compare_digest(
        expected_password_hash, user.password_hash
    ):
        raise HTTPException(401, "Credentials changed. Please sign in again")
    token = secrets.token_urlsafe(48)
    session.add(
        LoginSession(
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            user_id=user.id,
            user_agent="".join(
                char for char in request.headers.get("user-agent", "") if char.isprintable()
            )[:256],
            expires_at=datetime.now(UTC) + timedelta(hours=8),
        )
    )
    audit(session, user, "login", str(user.id))
    await session.commit()
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=get_settings().session_cookie_secure,
        samesite="lax",
        max_age=28800,
        path="/",
    )
    return identity(user)


@router.post("/register", status_code=202)
async def register(
    payload: RegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await mail_limit(session, request, str(payload.email))
    # New usernames exclude @ so email and username login cannot become ambiguous.
    if "@" in payload.username:
        raise HTTPException(422, "Usernames must not contain @")
    existing = await session.scalar(
        select(User.id).where(
            (User.username == payload.username)
            | (User.email == str(payload.email))
            | (User.username == str(payload.email))
        )
    )
    if existing:
        raise HTTPException(
            409, "An account with these details already exists. Sign in or request a new code"
        )
    password_hash = await run_in_threadpool(hash_password, payload.password)
    user = User(
        username=payload.username,
        email=str(payload.email),
        email_verified=False,
        registration_pending=True,
        password_hash=password_hash,
        role="member",
        active=False,
    )
    session.add(user)
    try:
        await session.flush()
        audit(session, user, "account_registered", str(user.id))
        return await issue_code(session, str(payload.email), "register", user.id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, "An account with these details already exists") from exc


@router.post("/email/resend", status_code=202)
async def resend(
    payload: EmailRequest, request: Request, session: AsyncSession = Depends(get_session)
):
    await mail_limit(session, request, str(payload.email))
    user = await session.scalar(
        select(User).where(
            User.email == str(payload.email),
            User.email_verified.is_(False),
            User.active.is_(False),
            User.registration_pending.is_(True),
        )
    )
    return await issue_code(session, str(payload.email), "register", user.id if user else None)


@router.post("/email/bind", status_code=202)
async def bind_email(
    payload: BindRequest,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    await mail_limit(session, request, str(payload.email))
    if user.email_verified:
        raise HTTPException(409, "This account already has a verified email")
    if not await run_in_threadpool(verify_password, payload.password, user.password_hash):
        raise HTTPException(401, "Incorrect password")
    other = await session.scalar(
        select(User.id).where(
            User.id != user.id,
            (User.email == str(payload.email)) | (User.username == str(payload.email)),
        )
    )
    if other:
        raise HTTPException(409, "This email cannot be linked to this account")
    return await issue_code(session, str(payload.email), "bind", user.id)


@router.post("/email/verify")
async def verify_email(
    payload: CodeRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    require_origin(request)
    challenge = await consume_code(session, payload, ("register", "bind"))
    user = await session.scalar(select(User).where(User.id == challenge.user_id).with_for_update())
    if (
        not user
        or user.email_verified
        or (challenge.purpose == "bind" and not user.active)
        or (challenge.purpose == "register" and not user.registration_pending)
    ):
        await session.commit()
        raise HTTPException(400, "Invalid or expired verification code")
    if challenge.purpose == "register":
        if payload.password is None:
            raise HTTPException(422, "Set your password to activate this account")
        user.password_hash = await run_in_threadpool(hash_password, payload.password)
    user.email = challenge.email
    user.email_verified = True
    user.registration_pending = False
    user.active = True
    audit(session, user, "email_verified", str(user.id))
    try:
        return await start_session(session, user, response, request)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, "This email cannot be linked to this account") from exc


@router.post("/password/forgot", status_code=202)
async def forgot(
    payload: EmailRequest, request: Request, session: AsyncSession = Depends(get_session)
):
    await mail_limit(session, request, str(payload.email))
    user = await session.scalar(
        select(User).where(
            User.email == str(payload.email), User.email_verified.is_(True), User.active.is_(True)
        )
    )
    return await issue_code(session, str(payload.email), "reset", user.id if user else None)


@router.post("/password/reset")
async def reset_password(
    payload: ResetRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    require_origin(request)
    challenge = await consume_code(session, payload, ("reset",))
    user = await session.scalar(select(User).where(User.id == challenge.user_id).with_for_update())
    if not user or not user.active or not user.email_verified or user.email != challenge.email:
        await session.commit()
        raise HTTPException(400, "Invalid or expired verification code")
    user.password_hash = await run_in_threadpool(hash_password, payload.password)
    await session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    await session.execute(
        update(EmailChallenge).where(EmailChallenge.user_id == user.id).values(consumed=True)
    )
    audit(session, user, "password_reset", str(user.id))
    await session.commit()
    response.delete_cookie(
        COOKIE, path="/", secure=get_settings().session_cookie_secure, httponly=True, samesite="lax"
    )
    return {"ok": True}


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    if request.headers.get("origin") not in get_settings().cors_origins:
        raise HTTPException(403, "Request origin is not allowed")
    # Persistent failed-attempt throttling also works across API workers.
    from sqlalchemy import func

    identifier = payload.username
    user = await session.scalar(select(User).where(User.username == identifier))
    if not user:
        with suppress(ValidationError):
            identifier = str(EmailRequest(email=identifier).email)
        user = await session.scalar(
            select(User).where(User.email == identifier, User.email_verified.is_(True))
        )
    throttle_key = str(user.id) if user else hashlib.sha256(identifier.encode()).hexdigest()
    cutoff = datetime.now(UTC) - timedelta(minutes=15)
    failures = await session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.action == "login_failed",
            AuditEvent.actor_name == throttle_key,
            AuditEvent.created_at >= cutoff,
        )
    )
    if failures >= 10:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes")
    checked_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
    valid = await run_in_threadpool(verify_password, payload.password, checked_hash)
    if not user or not user.active or not valid:
        session.add(
            AuditEvent(actor_name=throttle_key, action="login_failed", resource_id="", details={})
        )
        await session.commit()
        raise HTTPException(401, "Incorrect username or password")
    return await start_session(
        session, user, response, request, expected_password_hash=checked_hash
    )


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return identity(user)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    token = request.cookies.get(COOKIE, "")
    await session.execute(
        delete(LoginSession).where(
            LoginSession.token_hash == hashlib.sha256(token.encode()).hexdigest()
        )
    )
    audit(session, user, "logout", str(user.id))
    await session.commit()
    response.delete_cookie(
        COOKIE, path="/", secure=get_settings().session_cookie_secure, httponly=True, samesite="lax"
    )
    return {"ok": True}


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


async def locked_account_session(request: Request, user: User, session: AsyncSession):
    # Re-read after taking the account lock: a concurrent disable or revocation must win.
    account = await session.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not account or not account.active:
        raise HTTPException(401, "Account unavailable")
    token = request.cookies.get(COOKIE, "")
    login = await session.scalar(
        select(LoginSession)
        .where(
            LoginSession.token_hash == hashlib.sha256(token.encode()).hexdigest(),
            LoginSession.user_id == account.id,
            LoginSession.expires_at > datetime.now(UTC),
        )
        .with_for_update()
    )
    if not login:
        raise HTTPException(401, "Session expired. Please sign in")
    return account, login


@router.get("/sessions")
async def list_sessions(
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = await session.scalars(
        select(LoginSession)
        .where(LoginSession.user_id == user.id, LoginSession.expires_at > datetime.now(UTC))
        .order_by(LoginSession.created_at.desc(), LoginSession.id)
    )
    current_hash = hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()
    return {
        "items": [
            {
                "id": row.id,
                "created_at": row.created_at,
                "expires_at": row.expires_at,
                "is_current": hmac.compare_digest(row.token_hash, current_hash),
                "user_agent": row.user_agent,
            }
            for row in rows
        ]
    }


@router.post("/sessions/revoke-others")
async def revoke_other_sessions(
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    account, login = await locked_account_session(request, user, session)
    result = await session.execute(
        delete(LoginSession).where(LoginSession.user_id == account.id, LoginSession.id != login.id)
    )
    audit(session, account, "sessions_revoked", str(account.id), {"revoked": result.rowcount})
    await session.commit()
    return {"ok": True, "revoked": result.rowcount}


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: uuid.UUID,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    account, login = await locked_account_session(request, user, session)
    result = await session.execute(
        delete(LoginSession).where(
            LoginSession.user_id == account.id, LoginSession.id == session_id
        )
    )
    if not result.rowcount:
        raise HTTPException(404, "Session not found")
    signed_out = login.id == session_id
    audit(session, account, "session_revoked", str(session_id))
    await session.commit()
    if signed_out:
        response.delete_cookie(
            COOKIE,
            path="/",
            secure=get_settings().session_cookie_secure,
            httponly=True,
            samesite="lax",
        )
    return {"ok": True, "signed_out": signed_out}


@router.post("/password/change")
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    account, _ = await locked_account_session(request, user, session)
    from sqlalchemy import func

    failures = await session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.action == "password_change_failed",
            AuditEvent.actor_id == account.id,
            AuditEvent.created_at >= datetime.now(UTC) - timedelta(minutes=15),
        )
    )
    if failures >= 10:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes")
    if not await run_in_threadpool(
        verify_password, payload.current_password, account.password_hash
    ):
        audit(session, account, "password_change_failed", str(account.id))
        await session.commit()
        raise HTTPException(401, "Incorrect current password")
    if hmac.compare_digest(payload.current_password.encode(), payload.new_password.encode()):
        raise HTTPException(422, "Choose a password different from your current password")
    account.password_hash = await run_in_threadpool(hash_password, payload.new_password)
    await session.execute(delete(LoginSession).where(LoginSession.user_id == account.id))
    await session.execute(
        update(EmailChallenge).where(EmailChallenge.user_id == account.id).values(consumed=True)
    )
    audit(session, account, "password_changed", str(account.id))
    return await start_session(session, account, response, request)
