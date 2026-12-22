"""Database-backed AI admission, conservative reservations and expiring concurrency leases."""

import asyncio
import hashlib
import json
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, Decimal

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.auth import current_user, require_verified
from opendpp.config import configured_ai_key, configured_ai_model, get_settings
from opendpp.db import get_session
from opendpp.models.ai_usage import AIRequest, AIReservation
from opendpp.models.operations import User

ai_usage_router = APIRouter(tags=["operations"])
LOCK_ID = 127202611
_sqlite_lock = asyncio.Lock()


def now_utc():
    return datetime.now(UTC)


def day_start(now):
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


@asynccontextmanager
async def accounting_lock(session: AsyncSession):
    if session.bind.dialect.name == "postgresql":
        await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_ID})
        try:
            yield
        except BaseException:
            await session.rollback()
            raise
    else:
        # Test-only SQLite fallback. Production requires PostgreSQL for process-wide locking.
        async with _sqlite_lock:
            try:
                yield
            except BaseException:
                await session.rollback()
                raise


async def optional_user(request: Request, session: AsyncSession):
    if not request.cookies.get("originweave_session"):
        return None
    try:
        return await current_user(request, session)
    except HTTPException as failure:
        if failure.status_code == 401:
            return None
        raise


async def admit_request(session: AsyncSession, request: Request, endpoint: str, user=None):
    settings = get_settings()
    user = user or await optional_user(request, session)
    actor = hashlib.sha256(
        (request.client.host if request.client else "unknown").encode()
    ).hexdigest()
    now = now_utc()
    async with accounting_lock(session):
        windows = [
            (
                now - timedelta(minutes=1),
                settings.ai_ip_requests_per_minute,
                settings.ai_user_requests_per_minute,
                settings.ai_global_requests_per_minute,
            ),
            (
                day_start(now),
                settings.ai_ip_requests_per_day,
                settings.ai_user_requests_per_day,
                settings.ai_global_requests_per_day,
            ),
        ]
        for cutoff, ip_limit, user_limit, global_limit in windows:
            base = select(func.count()).select_from(AIRequest).where(AIRequest.created_at >= cutoff)
            if (
                await session.scalar(base) >= global_limit
                or await session.scalar(base.where(AIRequest.actor_hash == actor)) >= ip_limit
            ):
                raise HTTPException(
                    429, "AI request limit reached. Try again later", headers={"Retry-After": "60"}
                )
            if (
                user
                and await session.scalar(base.where(AIRequest.user_id == user.id)) >= user_limit
            ):
                raise HTTPException(
                    429,
                    "Account AI request limit reached. Try again later",
                    headers={"Retry-After": "60"},
                )
        entry = AIRequest(
            actor_hash=actor,
            user_id=user.id if user else None,
            endpoint=endpoint,
            cached=False,
            created_at=now,
        )
        session.add(entry)
        await session.commit()
    return entry


def output_limit(endpoint: str):
    base = get_settings().llm_max_output_tokens
    return min(base * 4, 4096) if endpoint == "translate" else base


def check_source(data: dict):
    encoded = json.dumps(data, ensure_ascii=False, indent=2).encode()
    if len(encoded) > get_settings().ai_max_source_bytes:
        raise HTTPException(413, "Passport data is too large for AI processing")
    return encoded


async def reserve_call(
    session: AsyncSession, request: AIRequest, system: str, messages: list[dict]
):
    settings = get_settings()
    real = settings.llm_provider in ("anthropic", "deepseek")
    if settings.llm_provider not in ("mock", "anthropic", "deepseek"):
        raise HTTPException(503, "AI provider is not configured")
    if real and not configured_ai_key(settings):
        raise HTTPException(503, "AI provider is not configured")
    prices = (settings.ai_input_usd_per_million_tokens, settings.ai_output_usd_per_million_tokens)
    if real and (any(price is None or price <= 0 for price in prices) or settings.ai_daily_budget_microusd is None or settings.ai_daily_budget_microusd <= 0):
        raise HTTPException(503, "AI budget pricing is not configured")
    # UTF-8 bytes plus protocol allowance are conservative accounting units, not a tokenizer
    # result or provider invoice. The exact same prompt builders feed the provider and guard.
    input_tokens = (
        len(system.encode()) + len(json.dumps(messages, ensure_ascii=False).encode()) + 4096
        if real
        else 0
    )
    output_tokens = output_limit(request.endpoint) if real else 0
    cost = None
    if real and prices[0] is not None:
        cost = int(
            (
                Decimal(input_tokens) * prices[0] + Decimal(output_tokens) * prices[1]
            ).to_integral_value(rounding=ROUND_CEILING)
        )
    now = now_utc()
    async with accounting_lock(session):
        await session.execute(
            update(AIReservation)
            .where(
                AIReservation.status.in_(("reserved", "running")), AIReservation.expires_at <= now
            )
            .values(status="expired")
        )
        active = (
            select(func.count())
            .select_from(AIReservation)
            .where(
                AIReservation.status.in_(("reserved", "running")), AIReservation.expires_at > now
            )
        )
        if await session.scalar(active) >= settings.ai_global_concurrency:
            raise HTTPException(429, "AI is busy. Try again shortly", headers={"Retry-After": "15"})
        same_actor = select(AIRequest.id).where(AIRequest.actor_hash == request.actor_hash)
        own_active = active.where(AIReservation.request_id.in_(same_actor))
        if await session.scalar(own_active) >= settings.ai_actor_concurrency:
            raise HTTPException(429, "Another AI request is already running for this source")
        if (
            request.user_id
            and await session.scalar(active.where(AIReservation.user_id == request.user_id))
            >= settings.ai_actor_concurrency
        ):
            raise HTTPException(429, "Another AI request is already running for this account")
        daily = select(
            func.coalesce(
                func.sum(
                    AIReservation.input_tokens_reserved + AIReservation.output_tokens_reserved
                ),
                0,
            ),
            func.coalesce(func.sum(AIReservation.cost_microusd_reserved), 0),
        ).where(AIReservation.created_at >= day_start(now))
        tokens_today, cost_today = (await session.execute(daily)).one()
        if tokens_today + input_tokens + output_tokens > settings.ai_daily_token_budget:
            raise HTTPException(429, "Daily AI token budget reached. Try again tomorrow")
        if (
            cost is not None
            and settings.ai_daily_budget_microusd is not None
            and cost_today + cost > settings.ai_daily_budget_microusd
        ):
            raise HTTPException(429, "Daily AI cost reservation budget reached. Try again tomorrow")
        lease = AIReservation(
            request_id=request.id,
            user_id=request.user_id,
            endpoint=request.endpoint,
            provider=settings.llm_provider,
            model=configured_ai_model(settings),
            status="reserved",
            input_tokens_reserved=input_tokens,
            output_tokens_reserved=output_tokens,
            cost_microusd_reserved=cost,
            created_at=now,
            expires_at=now + timedelta(seconds=settings.ai_execution_timeout_seconds + 30),
        )
        session.add(lease)
        await session.commit()
    return lease


async def start_call(session: AsyncSession, reservation: AIReservation):
    now = now_utc()
    async with accounting_lock(session):
        result = await session.execute(
            update(AIReservation)
            .where(
                AIReservation.id == reservation.id,
                AIReservation.status == "reserved",
                AIReservation.expires_at > now,
            )
            .values(
                status="running",
                expires_at=now
                + timedelta(seconds=get_settings().ai_execution_timeout_seconds + 30),
            )
            .returning(AIReservation.id)
        )
        if not result.scalar_one_or_none():
            raise HTTPException(429, "AI reservation expired. Please try again")
        await session.commit()


async def finish_call(session: AsyncSession, reservation: AIReservation, status: str):
    # No refund: requests may have reached the supplier even when local delivery failed.
    identifier = reservation.id
    await session.rollback()
    await session.execute(
        update(AIReservation)
        .where(AIReservation.id == identifier, AIReservation.status.in_(("reserved", "running")))
        .values(status=status, expires_at=now_utc())
    )
    await session.commit()


async def release_call(session: AsyncSession, reservation: AIReservation, status: str):
    # SSE disconnect cancellation must not interrupt lease release. A failed database
    # write still leaves a bounded lease, with its daily reservation charged in full.
    with anyio.CancelScope(shield=True):
        try:
            async with asyncio.timeout(5):
                await finish_call(session, reservation, status)
        except Exception as exc:
            logging.getLogger(__name__).error(
                "AI lease finalization failed (%s)", type(exc).__name__
            )


async def mark_cached(session: AsyncSession, request: AIRequest):
    request.cached = True
    await session.commit()


@ai_usage_router.get("/api/operations/ai-usage")
async def usage(
    response: Response,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    if user.role != "admin":
        raise HTTPException(403, "Administrator role required")
    require_verified(user)
    response.headers["Cache-Control"] = "private, no-store"
    settings = get_settings()
    now = now_utc()
    cutoff = day_start(now)
    requests = await session.scalar(
        select(func.count()).select_from(AIRequest).where(AIRequest.created_at >= cutoff)
    )
    cached = await session.scalar(
        select(func.count())
        .select_from(AIRequest)
        .where(AIRequest.created_at >= cutoff, AIRequest.cached.is_(True))
    )
    rows = list(
        (
            await session.scalars(
                select(AIReservation)
                .where(AIReservation.created_at >= cutoff)
                .order_by(AIReservation.created_at.desc())
            )
        ).all()
    )
    active = await session.scalar(
        select(func.count())
        .select_from(AIReservation)
        .where(AIReservation.status.in_(("reserved", "running")), AIReservation.expires_at > now)
    )
    return {
        "day": cutoff.date().isoformat(),
        "provider": settings.llm_provider,
        "model": configured_ai_model(settings),
        "accounting": "conservative_reservations_not_provider_invoice",
        "cost_mode": "configured_price_reservation"
        if all(price is not None and price > 0 for price in (settings.ai_input_usd_per_million_tokens, settings.ai_output_usd_per_million_tokens))
        else "token_only",
        "limits": {
            "ip_per_minute": settings.ai_ip_requests_per_minute,
            "ip_per_day": settings.ai_ip_requests_per_day,
            "user_per_minute": settings.ai_user_requests_per_minute,
            "user_per_day": settings.ai_user_requests_per_day,
            "global_per_minute": settings.ai_global_requests_per_minute,
            "global_per_day": settings.ai_global_requests_per_day,
            "daily_tokens": settings.ai_daily_token_budget,
            "daily_cost_microusd": settings.ai_daily_budget_microusd,
            "global_concurrency": settings.ai_global_concurrency,
            "actor_concurrency": settings.ai_actor_concurrency,
            "max_output_tokens": settings.llm_max_output_tokens,
            "translation_max_output_tokens": output_limit("translate"),
            "execution_timeout_seconds": settings.ai_execution_timeout_seconds,
        },
        "usage": {
            "requests": requests,
            "cached_requests": cached,
            "reservations": len(rows),
            "real_reservations": sum(row.provider != "mock" for row in rows),
            "reserved_tokens": sum(
                row.input_tokens_reserved + row.output_tokens_reserved for row in rows
            ),
            "reserved_cost_microusd": sum(row.cost_microusd_reserved or 0 for row in rows),
            "active_leases": active,
        },
        "recent": [
            {
                "id": str(row.id),
                "endpoint": row.endpoint,
                "provider": row.provider,
                "model": row.model,
                "status": "expired"
                if row.status in ("reserved", "running")
                and row.expires_at.replace(tzinfo=UTC) <= now
                else row.status,
                "input_tokens_reserved": row.input_tokens_reserved,
                "output_tokens_reserved": row.output_tokens_reserved,
                "cost_microusd_reserved": row.cost_microusd_reserved,
                "created_at": row.created_at,
                "expires_at": row.expires_at,
                "user_id": str(row.user_id) if row.user_id else None,
            }
            for row in rows[:25]
        ],
    }


def install_ai_limits(app):
    class BodyLimit:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            protected = (
                scope.get("path", "").startswith("/api/chat/")
                or scope.get("path") == "/api/validate/semantic"
                or scope.get("path") == "/api/validate/basic"
            )
            if scope["type"] != "http" or not protected:
                return await self.app(scope, receive, send)
            limit = get_settings().ai_max_body_bytes
            chunks = []
            size = 0
            deadline = asyncio.get_running_loop().time() + 10
            while True:
                try:
                    remaining = deadline - asyncio.get_running_loop().time()
                    if remaining <= 0:
                        raise TimeoutError
                    message = await asyncio.wait_for(receive(), remaining)
                except TimeoutError:
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 408,
                            "headers": [(b"content-type", b"application/json")],
                        }
                    )
                    await send(
                        {
                            "type": "http.response.body",
                            "body": b'{"detail":"AI request body timed out"}',
                        }
                    )
                    return
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > limit:
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 413,
                            "headers": [(b"content-type", b"application/json")],
                        }
                    )
                    await send(
                        {
                            "type": "http.response.body",
                            "body": b'{"detail":"AI request body is too large"}',
                        }
                    )
                    return
                if chunk:
                    chunks.append(chunk)
                if not message.get("more_body", False):
                    break
            consumed = False

            async def buffered():
                nonlocal consumed
                if not consumed:
                    consumed = True
                    return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
                return await receive()

            await self.app(scope, buffered, send)

    app.add_middleware(BodyLimit)
