"""MockChatProvider — canned but plausible responses.

Used only when LLM_PROVIDER=mock. Lets the
demo and CI run without a live key. Behavior is deterministic so tests can
assert against it.
"""

from __future__ import annotations

import asyncio
import copy
from collections.abc import AsyncIterator

from opendpp.llm.provider import ChatMessage, SemanticWarning
from opendpp.llm.translation import TRANSLATED_TEXT_PATHS

_LANG_PREFIX = {
    "de": "[DE] ",
    "fr": "[FR] ",
    "ar": "[AR] ",
    "en": "",
}

# Deterministic Chinese replacements keep the local mock demo readable. The real
# provider performs the full translation; unknown strings stay unchanged.
_ZH_TEXT = {
    "Atelier Organic Cotton Tee": "Atelier 有机棉 T 恤",
    "Northwave Recycled Denim Jeans": "Northwave 再生牛仔长裤",
    "Soraya Wool–Linen Jacket": "Soraya 羊毛亚麻夹克",  # noqa: RUF001 - product name uses an en dash
    "Organic Cotton": "有机棉",
    "Elastane": "氨纶",
    "Recycled Cotton": "再生棉",
    "Responsible Wool": "责任羊毛",
    "European Linen": "欧洲亚麻",
    "Wash cold at 30°C": "30°C 冷水洗涤",
    "Wash at 30C": "30°C 冷水洗涤",
    "Do not tumble dry": "不可烘干",
    "Iron on low heat": "低温熨烫",
    "Small holes can be darned with matching organic cotton thread.": "小洞可用同色有机棉线织补。",
    "Repair at a local textile workshop.": "可在当地纺织工坊维修。",
    "Added supply-chain detail and refreshed certificate evidence.": "补充了供应链细节，并更新了证书证据。",  # noqa: RUF001 - Chinese punctuation is intentional
    "Rua Têxtil 14, 4400-001 Porto, Portugal": "葡萄牙波尔图 4400-001，纺织街 14 号",  # noqa: RUF001 - Chinese comma is intentional
}


def _zh_string(value: str) -> str:
    return _ZH_TEXT.get(value, value)


def _translate_strings(node, target_lang: str, path=()):
    if isinstance(node, dict):
        return {key: _translate_strings(value, target_lang, (*path, key)) for key, value in node.items()}
    if isinstance(node, list):
        return [_translate_strings(value, target_lang, (*path, "*")) for value in node]
    if isinstance(node, str) and path in TRANSLATED_TEXT_PATHS and target_lang != "en":
        if target_lang == "zh":
            return _zh_string(node)
        return f"{_LANG_PREFIX.get(target_lang, '')}{node}"
    return node


class MockChatProvider:
    """Deterministic stand-in for tests and explicit local mock mode."""

    async def stream_chat(
        self,
        *,
        system: str,
        messages: list[ChatMessage],
    ) -> AsyncIterator[str]:
        last_user = next((m for m in reversed(messages) if m.role == "user"), None)
        question = last_user.content if last_user else ""
        reply = (
            "I'm the OriginWeave mock assistant — running in explicit mock mode. "
            "In a real deployment I'd ground my answer in the product's Digital "
            f"Product Passport. You asked: {question!r}."
        )
        # Stream in small chunks so the SSE plumbing exercises real delivery.
        for chunk in reply.split(" "):
            await asyncio.sleep(0)
            yield chunk + " "

    async def translate(self, *, source: dict, target_lang: str) -> dict:
        await asyncio.sleep(0)
        translated = copy.deepcopy(source)
        return _translate_strings(translated, target_lang)

    async def validate_semantic(self, *, dpp_data: dict) -> list[SemanticWarning]:
        warnings: list[SemanticWarning] = []
        composition = dpp_data.get("composition") or {}
        materials = composition.get("materials") or []
        total = sum((m.get("percentage") or 0) for m in materials)
        if materials and abs(total - 100) > 0.01:
            warnings.append(
                SemanticWarning(
                    severity="error",
                    field="composition.materials",
                    message=f"Material percentages sum to {total}, expected 100.",
                )
            )
        return warnings
