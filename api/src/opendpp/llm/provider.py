"""LLM provider abstraction.

Real LLM calls go through `AnthropicChatProvider`; tests and explicit mock mode
use `MockChatProvider`. Missing real credentials fail closed.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal, Protocol

from fastapi import HTTPException

from opendpp.config import configured_anthropic_key, get_settings

logger = logging.getLogger(__name__)

Role = Literal["user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class SemanticWarning:
    """A non-blocking concern flagged by the LLM about draft DPP data."""

    severity: Literal["info", "warning", "error"]
    field: str | None
    message: str


class ChatProvider(Protocol):
    """Minimal surface every LLM provider must satisfy.

    Methods return either a single string or an async iterator of token chunks.
    Providers MUST be safe to call concurrently from FastAPI request handlers.
    """

    async def stream_chat(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
    ) -> AsyncIterator[str]:
        """Stream a chat completion. Yields text deltas as they arrive."""
        ...

    async def translate(self, *, source: dict, target_lang: str) -> dict:
        """Translate user-facing strings in a DPP JSON document.

        Returns a copy of `source` with translatable strings replaced.
        """
        ...

    async def validate_semantic(self, *, dpp_data: dict) -> list[SemanticWarning]:
        """Inspect a draft DPP and return any semantic issues found."""
        ...


@lru_cache
def get_provider() -> ChatProvider:
    """Return the explicitly configured provider; missing real credentials fail closed."""
    settings = get_settings()
    requested = settings.llm_provider

    if requested == "mock":
        from opendpp.llm.mock import MockChatProvider

        logger.info("LLM provider: mock (explicitly selected)")
        return MockChatProvider()

    if requested == "deepseek":
        from opendpp.config import configured_deepseek_key
        from opendpp.llm.deepseek_provider import DeepSeekChatProvider

        key = configured_deepseek_key(settings)
        if not key:
            raise HTTPException(503, "AI provider is not configured")
        return DeepSeekChatProvider(
            api_key=key,
            model=settings.deepseek_model,
            max_output_tokens=settings.llm_max_output_tokens,
        )

    if requested == "anthropic":
        if not configured_anthropic_key(settings):
            raise HTTPException(503, "AI provider is not configured")

        from opendpp.llm.anthropic_provider import AnthropicChatProvider

        logger.info("LLM provider: anthropic (model=%s)", settings.anthropic_model)
        return AnthropicChatProvider(  # type: ignore[return-value]
            api_key=configured_anthropic_key(settings),
            model=settings.anthropic_model,
            max_output_tokens=settings.llm_max_output_tokens,
        )

    raise HTTPException(503, "AI provider is not configured")
