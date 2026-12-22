import copy
import json

import httpx
import pytest
from fastapi import HTTPException

from opendpp.ai_guard import reserve_call
from opendpp.config import get_settings
from opendpp.llm import ChatMessage, get_provider
from opendpp.llm.deepseek_provider import DeepSeekChatProvider
from opendpp.llm.translation import check_translation
from opendpp.models.ai_usage import AIRequest


def provider(monkeypatch, handler):
    instance = DeepSeekChatProvider(api_key="test-provider-secret", model="deepseek-flash")
    monkeypatch.setattr(instance, "_client", lambda: httpx.AsyncClient(base_url="https://api.deepseek.com", transport=httpx.MockTransport(handler)))
    return instance


async def test_stream_uses_verified_protocol_and_ignores_reasoning(monkeypatch):
    def handler(request):
        payload = json.loads(request.content)
        assert payload["model"] == "deepseek-flash"
        assert payload["thinking"] == {"type": "disabled"}
        assert payload["stream"] and payload["max_tokens"] == 1024
        chunks = [
            {"choices": [{"delta": {"reasoning_content": "hidden"}, "finish_reason": None}]},
            {"choices": [{"delta": {"content": "Cotton"}, "finish_reason": None}]},
            {"choices": [{"delta": {}, "finish_reason": "stop"}]},
        ]
        return httpx.Response(200, text="".join("data: " + json.dumps(c) + "\n\n" for c in chunks) + "data: [DONE]\n\n")
    instance = provider(monkeypatch, handler)
    assert [chunk async for chunk in instance.stream_chat(system="source", messages=[ChatMessage(role="user", content="materials?")])] == ["Cotton"]


@pytest.mark.parametrize("body", ['data: [DONE]\n\n', 'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\n', 'data: invalid\n\n'])
async def test_stream_rejects_partial_or_invalid_output(monkeypatch, body):
    instance = provider(monkeypatch, lambda request: httpx.Response(200, text=body))
    with pytest.raises(ValueError):
        _ = [chunk async for chunk in instance.stream_chat(system="source", messages=[])]


async def test_semantic_json_wrapper_and_strict_warning_types(monkeypatch):
    def handler(request):
        payload = json.loads(request.content)
        assert payload["response_format"] == {"type": "json_object"}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"warnings": [{"severity": "warning", "field": "composition.materials", "message": "Check the evidence."}]})}}]})
    instance = provider(monkeypatch, handler)
    assert (await instance.validate_semantic(dpp_data={}))[0].severity == "warning"
    monkeypatch.setattr(instance, "_json", invalid_warning)
    with pytest.raises(ValueError):
        await instance.validate_semantic(dpp_data={})


async def invalid_warning(*args):
    return {"warnings": [{"severity": "passed", "message": "approved"}]}


async def test_provider_errors_are_generic_and_not_retried(monkeypatch):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(401, json={"error": "test-provider-secret"})
    instance = provider(monkeypatch, handler)
    with pytest.raises(ValueError, match=r"^AI provider request failed$"):
        await instance.translate(source={}, target_lang="fr")
    assert len(calls) == 1


def test_translation_preserves_identifiers_and_structure(textile_dpp_data):
    changed = copy.deepcopy(textile_dpp_data)
    changed["identification"]["productName"] = "T-shirt en coton"
    check_translation(textile_dpp_data, changed)
    changed["identification"]["gtin"] = "00000000000000"
    with pytest.raises(ValueError, match="protected"):
        check_translation(textile_dpp_data, changed)
    changed = copy.deepcopy(textile_dpp_data)
    changed["composition"]["materials"] = []
    with pytest.raises(ValueError, match="structure"):
        check_translation(textile_dpp_data, changed)


async def test_deepseek_requires_key_and_budget_and_records_model(session_factory, monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "deepseek")
    monkeypatch.setattr(settings, "deepseek_api_key_file", tmp_path / "missing")
    get_provider.cache_clear()
    try:
        with pytest.raises(HTTPException):
            get_provider()
        secret = tmp_path / "key"
        secret.write_text("test-key")
        monkeypatch.setattr(settings, "deepseek_api_key_file", secret)
        assert isinstance(get_provider(), DeepSeekChatProvider)
        async with session_factory() as session:
            request = AIRequest(actor_hash="test-source", endpoint="chat", cached=False)
            session.add(request)
            await session.commit()
            monkeypatch.setattr(settings, "ai_daily_budget_microusd", 0)
            with pytest.raises(HTTPException, match="503"):
                await reserve_call(session, request, "source", [])
            from decimal import Decimal
            monkeypatch.setattr(settings, "ai_input_usd_per_million_tokens", Decimal("0.3"))
            monkeypatch.setattr(settings, "ai_output_usd_per_million_tokens", Decimal("1.2"))
            monkeypatch.setattr(settings, "ai_daily_budget_microusd", 100000)
            lease = await reserve_call(session, request, "source", [])
            assert lease.provider == "deepseek" and lease.model == "deepseek-flash"
            assert lease.cost_microusd_reserved > 0
    finally:
        get_provider.cache_clear()
