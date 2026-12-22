"""AnthropicChatProvider — real Claude calls.

Uses the async Anthropic SDK. Streaming for chat (better UX), regular
non-streaming requests for translation and semantic validation (we want
the whole JSON document before we hand it off).
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from anthropic import AsyncAnthropic

from opendpp.config import get_settings
from opendpp.llm.prompts import (
    TRANSLATE_SYSTEM,
    VALIDATE_SYSTEM,
    translation_prompt,
    validation_prompt,
)
from opendpp.llm.provider import ChatMessage, SemanticWarning

logger = logging.getLogger(__name__)


class AnthropicChatProvider:
    """Streaming Claude provider for OpenDPP.

    Designed to be safe for concurrent FastAPI request handlers.
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        max_output_tokens: int = 1024,
    ) -> None:
        self._client = AsyncAnthropic(
            api_key=api_key, max_retries=0, timeout=get_settings().ai_execution_timeout_seconds
        )
        self._model = model
        self._max_tokens = max_output_tokens

    async def stream_chat(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
    ) -> AsyncIterator[str]:
        anthropic_messages: list[dict[str, Any]] = [
            {"role": m.role, "content": m.content} for m in messages
        ]
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=self._max_tokens,
            system=system,
            messages=anthropic_messages,
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def translate(self, *, source: dict, target_lang: str) -> dict:
        user_prompt = translation_prompt(source, target_lang)
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=min(self._max_tokens * 4, 4096),
            system=TRANSLATE_SYSTEM,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")
        cleaned = _strip_code_fences(text)
        try:
            translated = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            logger.warning("Anthropic translation returned invalid JSON")
            raise ValueError("LLM translation did not return valid JSON") from exc
        if not isinstance(translated, dict):
            raise ValueError("LLM translation must return a JSON object")
        return translated

    async def validate_semantic(self, *, dpp_data: dict) -> list[SemanticWarning]:
        user_prompt = validation_prompt(dpp_data)
        response = await self._client.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            system=VALIDATE_SYSTEM,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")
        cleaned = _strip_code_fences(text)
        try:
            raw = json.loads(cleaned)
        except json.JSONDecodeError:
            raise ValueError("AI validation did not return valid JSON") from None
        if not isinstance(raw, list) or len(raw) > 100:
            raise ValueError("AI validation did not return a warning list")

        warnings: list[SemanticWarning] = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("AI validation returned invalid warning data")
            severity = item.get("severity")
            field = item.get("field")
            message = item.get("message")
            if (
                severity not in ("info", "warning", "error")
                or (field is not None and not isinstance(field, str))
                or not isinstance(message, str)
                or len(message) > 2000
            ):
                raise ValueError("AI validation returned invalid warning data")
            warnings.append(
                SemanticWarning(
                    severity=severity,
                    field=field,
                    message=message,
                )
            )
        return warnings


def _strip_code_fences(text: str) -> str:
    """Best-effort strip of ```json ... ``` wrappers."""
    stripped = text.strip()
    if stripped.startswith("```"):
        # remove opening fence (with optional language tag)
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else stripped[3:]
        if stripped.endswith("```"):
            stripped = stripped[:-3]
    return stripped.strip()
