"""Public, quota-controlled SSE chat grounded in one published passport."""

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from opendpp.ai_guard import admit_request, check_source, release_call, reserve_call, start_call
from opendpp.config import get_settings
from opendpp.db import get_session
from opendpp.llm import ChatMessage, get_provider
from opendpp.llm.prompts import build_chat_system
from opendpp.models import DPPRecord
from opendpp.passport_visibility import public_record_available

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: list[ChatTurn] = Field(min_length=1, max_length=16)


@router.post("/{record_id}")
async def chat(
    record_id: uuid.UUID,
    payload: ChatRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> EventSourceResponse:
    admission = await admit_request(session, request, "chat")
    record = await session.get(DPPRecord, record_id)
    if not await public_record_available(session, record):
        raise HTTPException(404, "DPP record not found")
    check_source(record.data)
    provider = get_provider()
    system = build_chat_system(record.data)
    messages = [ChatMessage(role=t.role, content=t.content) for t in payload.messages]
    reservation = await reserve_call(
        session, admission, system, [t.model_dump() for t in payload.messages]
    )

    async def event_stream():
        outcome = "cancelled"
        try:
            await start_call(session, reservation)
            async with asyncio.timeout(get_settings().ai_execution_timeout_seconds):
                returned_bytes = 0
                async for delta in provider.stream_chat(system=system, messages=messages):
                    returned_bytes += len(delta.encode())
                    if returned_bytes > 65536:
                        raise ValueError("AI output exceeds delivery limit")
                    yield {"event": "delta", "data": delta}
            outcome = "succeeded"
            yield {"event": "done", "data": ""}
        except Exception:
            outcome = "failed"
            yield {
                "event": "error",
                "data": "AI response could not be completed. Please try again later.",
            }
        finally:
            await release_call(session, reservation, outcome)

    return EventSourceResponse(event_stream())
