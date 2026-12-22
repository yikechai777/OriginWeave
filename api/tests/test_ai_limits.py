"""AI quota and failure-path coverage; no test contacts an external model."""

from datetime import timedelta

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from starlette.requests import Request

from opendpp.ai_guard import (
    admit_request,
    finish_call,
    install_ai_limits,
    now_utc,
    reserve_call,
    start_call,
)
from opendpp.config import get_settings
from opendpp.llm import get_provider
from opendpp.llm.mock import MockChatProvider
from opendpp.models.ai_usage import AIRequest, AIReservation


@pytest.fixture(autouse=True)
def mock_settings(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    get_settings.cache_clear()
    get_provider.cache_clear()
    yield
    get_settings.cache_clear()
    get_provider.cache_clear()


def request(ip="192.0.2.1"):
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/chat/test",
            "headers": [],
            "client": (ip, 12345),
        }
    )


def settings(monkeypatch, **values):
    for key, value in values.items():
        monkeypatch.setenv(key, str(value))
    get_settings.cache_clear()


async def seed(client, data):
    product = await client.post(
        "/api/products", json={"gtin": data["identification"]["gtin"], "name": "AI guard test"}
    )
    record = await client.post(
        "/api/dpp",
        json={
            "product_id": product.json()["id"],
            "lot": data["identification"]["lot"],
            "data": data,
        },
    )
    assert record.status_code == 201
    return record.json()["id"]


async def test_persistent_request_rate_across_sessions(session_factory, monkeypatch):
    settings(monkeypatch, AI_IP_REQUESTS_PER_MINUTE=1)
    async with session_factory() as first:
        await admit_request(first, request(), "translate")
    async with session_factory() as second:
        with pytest.raises(HTTPException) as blocked:
            await admit_request(second, request(), "translate")
        assert blocked.value.status_code == 429
        await admit_request(second, request("192.0.2.2"), "translate")
        assert await second.scalar(select(func.count()).select_from(AIRequest)) == 2


async def test_real_budget_kept_after_failed_call(session_factory, monkeypatch):
    settings(
        monkeypatch,
        LLM_PROVIDER="anthropic",
        ANTHROPIC_API_KEY="test-no-network",
        AI_DAILY_TOKEN_BUDGET=6000,
        AI_INPUT_USD_PER_MILLION_TOKENS="0.001",
        AI_OUTPUT_USD_PER_MILLION_TOKENS="0.002",
        AI_DAILY_BUDGET_MICROUSD=100,
    )
    async with session_factory() as session:
        admission = await admit_request(session, request(), "chat")
        reservation = await reserve_call(session, admission, "x", [])
        assert reservation.input_tokens_reserved == 4099
        assert reservation.output_tokens_reserved == 1024
        await start_call(session, reservation)
        await finish_call(session, reservation, "failed")
    async with session_factory() as session:
        admission = await admit_request(session, request(), "chat")
        with pytest.raises(HTTPException) as blocked:
            await reserve_call(session, admission, "x", [])
        assert blocked.value.status_code == 429
        saved = (await session.scalars(select(AIReservation))).one()
        assert saved.status == "failed"
        assert saved.input_tokens_reserved + saved.output_tokens_reserved == 5123


async def test_price_reservations_round_up_and_fail_closed(session_factory, monkeypatch):
    settings(
        monkeypatch,
        LLM_PROVIDER="anthropic",
        ANTHROPIC_API_KEY="test-no-network",
        AI_INPUT_USD_PER_MILLION_TOKENS="0.001",
        AI_OUTPUT_USD_PER_MILLION_TOKENS="0.002",
        AI_DAILY_BUDGET_MICROUSD=7,
    )
    async with session_factory() as session:
        admission = await admit_request(session, request(), "chat")
        saved = await reserve_call(session, admission, "x", [])
        assert saved.cost_microusd_reserved == 7
        await finish_call(session, saved, "succeeded")
        admission = await admit_request(session, request(), "chat")
        with pytest.raises(HTTPException) as blocked:
            await reserve_call(session, admission, "x", [])
        assert blocked.value.status_code == 429
    settings(monkeypatch, AI_OUTPUT_USD_PER_MILLION_TOKENS="")
    # Invalid monetary settings are rejected by Pydantic rather than silently treated as free.
    with pytest.raises(ValueError):
        get_settings()


async def test_missing_real_key_and_missing_price_do_not_call_provider(
    session_factory, monkeypatch
):
    settings(monkeypatch, LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="")
    async with session_factory() as session:
        admission = await admit_request(session, request(), "chat")
        with pytest.raises(HTTPException) as blocked:
            await reserve_call(session, admission, "x", [])
        assert blocked.value.status_code == 503
        assert await session.scalar(select(func.count()).select_from(AIReservation)) == 0
    settings(monkeypatch, ANTHROPIC_API_KEY="test-no-network", AI_DAILY_BUDGET_MICROUSD=100)
    async with session_factory() as session:
        admission = await admit_request(session, request(), "chat")
        with pytest.raises(HTTPException) as blocked:
            await reserve_call(session, admission, "x", [])
        assert blocked.value.status_code == 503
    settings(monkeypatch, AI_INPUT_USD_PER_MILLION_TOKENS="0.001", AI_OUTPUT_USD_PER_MILLION_TOKENS="0.002", AI_DAILY_BUDGET_MICROUSD=0)
    async with session_factory() as session:
        admission = await admit_request(session, request(), "chat")
        with pytest.raises(HTTPException) as blocked:
            await reserve_call(session, admission, "x", [])
        assert blocked.value.status_code == 503
        assert await session.scalar(select(func.count()).select_from(AIReservation)) == 0


async def test_expired_lease_is_reclaimed_but_not_restarted(session_factory, monkeypatch):
    async with session_factory() as session:
        first = await admit_request(session, request(), "chat")
        lease = await reserve_call(session, first, "x", [])
        next_request = await admit_request(session, request(), "chat")
        with pytest.raises(HTTPException):
            await reserve_call(session, next_request, "x", [])
    async with session_factory() as session:
        lease = (await session.scalars(select(AIReservation))).one()
        lease.expires_at = now_utc() - timedelta(seconds=1)
        await session.commit()
        original_id = lease.id
        with pytest.raises(HTTPException):
            await start_call(session, lease)
        admission = await admit_request(session, request(), "chat")
        fresh = await reserve_call(session, admission, "x", [])
        assert fresh.id != original_id
        assert await session.scalar(select(func.count()).select_from(AIReservation)) == 2


async def test_cache_hits_are_rate_limited_without_new_reservation(
    client, textile_dpp_data, monkeypatch
):
    identifier = await seed(client, textile_dpp_data)
    first = await client.get(f"/api/dpp/{identifier}/translate?lang=de")
    assert first.status_code == 200
    second = await client.get(f"/api/dpp/{identifier}/translate?lang=de")
    assert second.json()["cached"] is True
    usage = await client.get("/api/operations/ai-usage")
    assert usage.status_code == 200
    assert usage.json()["usage"]["reservations"] == 1
    assert usage.json()["usage"]["cached_requests"] == 1
    settings(monkeypatch, AI_IP_REQUESTS_PER_MINUTE=2)
    blocked = await client.get(f"/api/dpp/{identifier}/translate?lang=de")
    assert blocked.status_code == 429


async def test_model_errors_are_generic_and_real_reservation_is_retained(
    client, textile_dpp_data, monkeypatch
):
    from opendpp.routers import chat, translate, validate_semantic

    class Broken(MockChatProvider):
        async def stream_chat(self, **kwargs):
            yield "hello"
            raise RuntimeError("private-provider-api-key")

        async def translate(self, **kwargs):
            raise ValueError("private-provider-api-key")

        async def validate_semantic(self, **kwargs):
            raise RuntimeError("private-provider-api-key")

    for module in (chat, translate, validate_semantic):
        monkeypatch.setattr(module, "get_provider", lambda: Broken())
    identifier = await seed(client, textile_dpp_data)
    settings(monkeypatch, LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-no-network", AI_INPUT_USD_PER_MILLION_TOKENS="0.001", AI_OUTPUT_USD_PER_MILLION_TOKENS="0.002", AI_DAILY_BUDGET_MICROUSD=100000)
    response = await client.post(
        f"/api/chat/{identifier}", json={"messages": [{"role": "user", "content": "hello"}]}
    )
    assert b"event: error" in response.content
    assert "private-provider-api-key" not in response.text
    translated = await client.get(f"/api/dpp/{identifier}/translate?lang=de")
    assert translated.status_code == 502 and "private-provider-api-key" not in translated.text
    semantic = await client.post("/api/validate/semantic", json={"data": textile_dpp_data})
    assert semantic.status_code == 502 and "private-provider-api-key" not in semantic.text
    usage = (await client.get("/api/operations/ai-usage")).json()
    assert usage["usage"]["real_reservations"] == 3
    assert usage["usage"]["reserved_tokens"] > 0
    assert usage["usage"]["active_leases"] == 0
    assert all(item["status"] == "failed" for item in usage["recent"])


async def test_request_body_and_message_limits_are_enforced(client, textile_dpp_data):
    identifier = await seed(client, textile_dpp_data)
    response = await client.post(
        f"/api/chat/{identifier}", json={"messages": [{"role": "user", "content": "x" * 4001}]}
    )
    assert response.status_code == 422
    response = await client.post(
        f"/api/chat/{identifier}", json={"messages": [{"role": "user", "content": "x"}] * 17}
    )
    assert response.status_code == 422
    app = FastAPI()
    install_ai_limits(app)

    @app.post("/api/validate/semantic")
    async def target():
        raise AssertionError("Oversize body must not reach the endpoint")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as isolated:
        oversized = await isolated.post("/api/validate/semantic", content=b"x" * 70000)
        assert oversized.status_code == 413


async def test_semantic_requires_signin_and_admin_usage_requires_role(client, monkeypatch):
    from opendpp.auth import current_user
    from opendpp.main import app

    app.dependency_overrides.pop(current_user)
    assert (await client.post("/api/validate/semantic", json={"data": {}})).status_code == 401
    assert (await client.get("/api/operations/ai-usage")).status_code == 401


async def test_stream_disconnect_releases_lease_without_refund(
    client, session_factory, textile_dpp_data, monkeypatch
):
    import uuid

    from opendpp.routers import chat as chat_module
    from opendpp.routers.chat import ChatRequest, chat

    identifier = await seed(client, textile_dpp_data)
    monkeypatch.setattr(chat_module, "get_provider", lambda: MockChatProvider())
    settings(monkeypatch, LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-no-network", AI_INPUT_USD_PER_MILLION_TOKENS="0.001", AI_OUTPUT_USD_PER_MILLION_TOKENS="0.002", AI_DAILY_BUDGET_MICROUSD=100000)
    async with session_factory() as session:
        response = await chat(
            uuid.UUID(identifier),
            ChatRequest(messages=[{"role": "user", "content": "hello"}]),
            request(),
            session,
        )
        stream = response.body_iterator
        assert (await anext(stream))["event"] == "delta"
        await stream.aclose()
    async with session_factory() as session:
        saved = (await session.scalars(select(AIReservation))).one()
        assert saved.status == "cancelled"
        assert saved.expires_at.replace(tzinfo=now_utc().tzinfo) <= now_utc()
        assert saved.input_tokens_reserved > 0


async def test_hard_deadline_releases_lease_and_keeps_budget(client, textile_dpp_data, monkeypatch):
    import asyncio

    from opendpp.routers import validate_semantic

    class Slow(MockChatProvider):
        async def validate_semantic(self, **kwargs):
            await asyncio.sleep(5)
            return []

    monkeypatch.setattr(validate_semantic, "get_provider", lambda: Slow())
    settings(monkeypatch, LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="test-no-network", AI_INPUT_USD_PER_MILLION_TOKENS="0.001", AI_OUTPUT_USD_PER_MILLION_TOKENS="0.002", AI_DAILY_BUDGET_MICROUSD=100000)
    # Shorten the same hard deadline for this isolated test; production settings reject values below 5s.
    monkeypatch.setattr(get_settings(), "ai_execution_timeout_seconds", 0.01)
    response = await client.post("/api/validate/semantic", json={"data": textile_dpp_data})
    assert response.status_code == 502
    body = (await client.get("/api/operations/ai-usage")).json()
    assert body["usage"]["active_leases"] == 0
    assert body["usage"]["reserved_tokens"] > 0
    assert body["recent"][0]["status"] == "failed"


async def test_user_daily_limit_holds_across_source_addresses(session_factory, monkeypatch):
    from opendpp.models.operations import User

    settings(monkeypatch, AI_USER_REQUESTS_PER_DAY=1)
    async with session_factory() as session:
        user = User(
            username="ai-test-user",
            password_hash="unused",
            role="member",
            active=True,
            email_verified=True,
        )
        session.add(user)
        await session.commit()
        await admit_request(session, request("192.0.2.10"), "chat", user)
        with pytest.raises(HTTPException) as blocked:
            await admit_request(session, request("192.0.2.11"), "translate", user)
        assert blocked.value.status_code == 429
