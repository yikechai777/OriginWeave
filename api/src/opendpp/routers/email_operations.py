from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.auth import current_user, require_verified
from opendpp.config import get_settings
from opendpp.db import get_session
from opendpp.email_accounts import email_configuration
from opendpp.models.email_delivery import EmailDelivery
from opendpp.models.operations import User

router = APIRouter(tags=["operations"])


@router.get("/api/operations/email-status")
async def email_status(response: Response, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    if user.role != "admin":
        raise HTTPException(403, "Administrator role required")
    require_verified(user)
    response.headers["Cache-Control"] = "private, no-store"
    cutoff = datetime.now(UTC) - timedelta(hours=24)
    counts = dict((await session.execute(select(EmailDelivery.status, func.count()).where(EmailDelivery.created_at >= cutoff).group_by(EmailDelivery.status))).all())
    pending = await session.scalar(select(func.count()).select_from(EmailDelivery).where(EmailDelivery.status.in_(("queued", "retrying"))))
    oldest = await session.scalar(select(func.min(EmailDelivery.created_at)).where(EmailDelivery.status.in_(("queued", "retrying"))))
    rows = (await session.scalars(select(EmailDelivery).order_by(EmailDelivery.created_at.desc()).limit(10))).all()
    return {**email_configuration(), "counts_24h": counts, "pending": pending, "oldest_pending_at": oldest, "max_attempts": get_settings().email_max_delivery_attempts, "recent": [{"id": row.id, "status": row.status, "attempts": row.attempts, "error": row.error, "created_at": row.created_at, "sent_at": row.sent_at} for row in rows]}
