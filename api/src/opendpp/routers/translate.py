"""Quota-controlled translation with cache hits exempt from model reservations."""

import asyncio
import hashlib
import json
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.ai_guard import (
    admit_request,
    check_source,
    mark_cached,
    release_call,
    reserve_call,
    start_call,
)
from opendpp.config import configured_ai_model, get_settings
from opendpp.db import get_session
from opendpp.llm import get_provider
from opendpp.llm.prompts import TRANSLATE_SYSTEM, translation_prompt
from opendpp.llm.translation import check_translation
from opendpp.models import DPPRecord, TranslationCache
from opendpp.passport_visibility import public_record_available

router = APIRouter(prefix="/api/dpp", tags=["translate"])
Lang = Literal["en", "de", "fr", "ar", "zh", "cn"]


def _content_hash(data: dict) -> str:
    settings = get_settings()
    return hashlib.sha256(json.dumps(["translation-v2", settings.llm_provider, configured_ai_model(settings), data], ensure_ascii=False, sort_keys=True).encode()).hexdigest()


@router.get("/{record_id}/translate")
async def translate_dpp(
    record_id: uuid.UUID,
    request: Request,
    lang: Lang = Query(default="en"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    if lang == "cn":
        lang = "zh"
    admission = await admit_request(session, request, "translate")
    record = await session.get(DPPRecord, record_id)
    if not await public_record_available(session, record):
        raise HTTPException(404, "DPP record not found")
    source = record.data
    check_source(source)
    if lang == "en":
        await mark_cached(session, admission)
        return {"lang": lang, "data": source, "cached": False}
    translatable = dict(source)
    if record.change_summary:
        translatable["opendpp:changeSummary"] = record.change_summary
    digest = _content_hash(translatable)
    cached = (
        await session.execute(
            select(TranslationCache).where(
                TranslationCache.lang == lang, TranslationCache.content_hash == digest
            )
        )
    ).scalar_one_or_none()
    if cached is not None:
        result = cached.payload
        await mark_cached(session, admission)
        return {"lang": lang, "data": result, "cached": True}
    provider = get_provider()
    reservation = await reserve_call(
        session,
        admission,
        TRANSLATE_SYSTEM,
        [{"role": "user", "content": translation_prompt(translatable, lang)}],
    )
    outcome = "failed"
    try:
        await start_call(session, reservation)
        async with asyncio.timeout(get_settings().ai_execution_timeout_seconds):
            translated = await provider.translate(source=translatable, target_lang=lang)
            check_translation(translatable, translated)
            if (
                not isinstance(translated, dict)
                or len(json.dumps(translated, ensure_ascii=False).encode()) > 65536
            ):
                raise ValueError("AI output exceeds delivery limit")
        outcome = "succeeded"
    except Exception as exc:
        raise HTTPException(502, "AI translation could not be completed") from exc
    finally:
        await release_call(session, reservation, outcome)
    session.add(TranslationCache(lang=lang, content_hash=digest, payload=translated))
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
    return {"lang": lang, "data": translated, "cached": False}
