from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.auth import current_user
from opendpp.db import get_session
from opendpp.models.operations import AuditEvent, User

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
async def events(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    query = select(AuditEvent)
    if user.role != "admin":
        query = query.where(AuditEvent.actor_id == user.id)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = await session.scalars(
        query.order_by(AuditEvent.created_at.desc(), AuditEvent.id).offset(offset).limit(limit)
    )
    return {
        "total": total,
        "items": [
            {
                "id": row.id,
                "actor": row.actor_name,
                "action": row.action,
                "resource_id": row.resource_id,
                "details": row.details,
                "created_at": row.created_at,
            }
            for row in rows
        ],
    }
