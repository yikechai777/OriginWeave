"""DeepSeek Chat Completions with bounded responses and no automatic paid retries."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from opendpp.config import get_settings
from opendpp.llm.prompts import (
    TRANSLATE_SYSTEM,
    VALIDATE_SYSTEM,
    translation_prompt,
    validation_prompt,
)
from opendpp.llm.provider import ChatMessage, SemanticWarning


class DeepSeekChatProvider:
    def __init__(self, *, api_key: str, model: str, max_output_tokens: int = 1024):
        self._key = api_key
        self._model = model
        self._max_tokens = max_output_tokens

    def _client(self):
        return httpx.AsyncClient(
            base_url="https://api.deepseek.com",
            headers={"Authorization": "Bearer " + self._key},
            timeout=get_settings().ai_execution_timeout_seconds,
            follow_redirects=False,
            trust_env=False,
        )

    def _payload(self, system, messages, *, tokens=None, structured=False):
        payload = {
            "model": self._model,
            "messages": [{"role": "system", "content": system}, *messages],
            "max_tokens": tokens or self._max_tokens,
            "thinking": {"type": "disabled"},
            "temperature": 0.2,
        }
        if structured:
            payload["response_format"] = {"type": "json_object"}
        return payload

    async def stream_chat(self, *, system: str, messages: list[ChatMessage]) -> AsyncIterator[str]:
        payload = self._payload(system, [{"role": m.role, "content": m.content} for m in messages])
        payload["stream"] = True
        finished = False
        total = 0
        try:
            async with self._client() as client, client.stream("POST", "/chat/completions", json=payload) as response:
                if response.status_code != 200:
                    raise ValueError("AI provider request failed")
                async for line in response.aiter_lines():
                    total += len(line.encode())
                    if total > 524288 or len(line) > 65536:
                        raise ValueError("AI stream exceeds delivery limit")
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        if not finished:
                            raise ValueError("AI stream ended before completion")
                        return
                    chunk = json.loads(data)
                    if chunk.get("error"):
                        raise ValueError("AI provider request failed")
                    for choice in chunk["choices"]:
                        reason = choice.get("finish_reason")
                        if reason is not None:
                            if reason != "stop":
                                raise ValueError("AI response was incomplete")
                            finished = True
                        content = choice.get("delta", {}).get("content")
                        if content:
                            if not isinstance(content, str):
                                raise ValueError("AI returned invalid text")
                            yield content
            raise ValueError("AI stream disconnected before completion")
        except (httpx.HTTPError, KeyError, TypeError, json.JSONDecodeError):
            raise ValueError("AI provider response could not be completed") from None

    async def _json(self, system, prompt, tokens):
        payload = self._payload(system, [{"role": "user", "content": prompt}], tokens=tokens, structured=True)
        try:
            async with self._client() as client, client.stream("POST", "/chat/completions", json=payload) as response:
                if response.status_code != 200:
                    raise ValueError("AI provider request failed")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 262144:
                        raise ValueError("AI response exceeds delivery limit")
            choice = json.loads(body)["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ValueError("AI response was incomplete")
            result = json.loads(choice["message"]["content"])
            if not isinstance(result, dict):
                raise ValueError("AI response must be a JSON object")
            return result
        except (httpx.HTTPError, KeyError, IndexError, TypeError, json.JSONDecodeError):
            raise ValueError("AI provider returned invalid JSON") from None

    async def translate(self, *, source: dict, target_lang: str) -> dict:
        return await self._json(TRANSLATE_SYSTEM, translation_prompt(source, target_lang), min(self._max_tokens * 4, 4096))

    async def validate_semantic(self, *, dpp_data: dict) -> list[SemanticWarning]:
        # JSON object output is required by the provider; unwrap into the shared protocol.
        system = VALIDATE_SYSTEM.replace("Return ONLY a JSON array.", 'Return ONLY a JSON object with a "warnings" array.').replace("return an empty array [].", 'return {"warnings": []}.')
        prompt = validation_prompt(dpp_data) + '\nWrap the JSON warning array in {"warnings": [...]}.'
        result = await self._json(system, prompt, self._max_tokens)
        warnings = result.get("warnings")
        if not isinstance(warnings, list) or len(warnings) > 100:
            raise ValueError("AI validation did not return a warning list")
        output = []
        for item in warnings:
            if not isinstance(item, dict):
                raise ValueError("AI validation returned invalid warning data")
            severity, field, message = item.get("severity"), item.get("field"), item.get("message")
            if severity not in ("info", "warning", "error") or (field is not None and not isinstance(field, str)) or not isinstance(message, str) or not message.strip() or len(message) > 2000:
                raise ValueError("AI validation returned invalid warning data")
            output.append(SemanticWarning(severity=severity, field=field, message=message))
        return output
