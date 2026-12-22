"""Authenticated, quota-controlled semantic review of draft passport data."""

import asyncio
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.ai_guard import admit_request, check_source, release_call, reserve_call, start_call
from opendpp.auth import current_user, require_verified
from opendpp.config import get_settings
from opendpp.db import get_session
from opendpp.llm import get_provider
from opendpp.llm.prompts import VALIDATE_SYSTEM, validation_prompt
from opendpp.models.operations import User
from opendpp.validation import validate_dpp_data

router = APIRouter(prefix="/api/validate", tags=["validate"])


class SemanticValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = Field(default="textile-dpp.v1", max_length=64)
    data: dict[str, Any]


@router.post("/semantic")
async def validate_semantic(
    payload: SemanticValidateRequest,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    require_verified(user)
    admission = await admit_request(session, request, "semantic", user)
    check_source(payload.data)
    schema_errors = validate_dpp_data(payload.schema_version, payload.data)
    schema_issues = [{"path": list(e.absolute_path), "error": e.message} for e in schema_errors]
    provider = get_provider()
    reservation = await reserve_call(
        session,
        admission,
        VALIDATE_SYSTEM,
        [{"role": "user", "content": validation_prompt(payload.data)}],
    )
    outcome = "failed"
    try:
        await start_call(session, reservation)
        async with asyncio.timeout(get_settings().ai_execution_timeout_seconds):
            warnings = await provider.validate_semantic(dpp_data=payload.data)
            if len(warnings) > 100:
                raise ValueError("AI output exceeds warning limit")
        outcome = "succeeded"
    except Exception as exc:
        raise HTTPException(502, "AI semantic review could not be completed") from exc
    finally:
        await release_call(session, reservation, outcome)
    return {
        "schema_errors": schema_issues,
        "semantic_warnings": [asdict(w) for w in warnings],
        "ok": not schema_issues and not warnings,
    }
