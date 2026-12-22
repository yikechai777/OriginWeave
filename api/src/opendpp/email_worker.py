"""Retry transactional email without blocking account requests or storing cleartext codes."""
import asyncio
import logging
from datetime import UTC, datetime, timedelta

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from opendpp.config import get_settings
from opendpp.db import SessionLocal
from opendpp.email_accounts import mail_cipher, send_code
from opendpp.models.email_delivery import EmailDelivery
from opendpp.models.operations import EmailChallenge

logger = logging.getLogger(__name__)


async def process_delivery(session):
    now = datetime.now(UTC)
    # Lock one row through SMTP handoff. A second worker skips it; crash recovery
    # can redeliver the same code if SMTP accepted it before the database commit.
    delivery = await session.scalar(select(EmailDelivery).where(EmailDelivery.status.in_(("queued", "retrying")), EmailDelivery.next_attempt_at <= now).order_by(EmailDelivery.next_attempt_at, EmailDelivery.id).limit(1).with_for_update(skip_locked=True))
    if delivery is None:
        return False
    challenge = await session.get(EmailChallenge, delivery.challenge_id, populate_existing=True, with_for_update=True)
    if not challenge or challenge.consumed or challenge.expires_at.replace(tzinfo=UTC) <= now:
        delivery.status = "cancelled"
        delivery.encrypted_code = None
        await session.commit()
        return True
    delivery.attempts += 1
    try:
        code = mail_cipher().decrypt(delivery.encrypted_code).decode("ascii")
        await run_in_threadpool(send_code, challenge.email, code, challenge.purpose)
        delivery.status = "sent"
        delivery.sent_at = datetime.now(UTC)
        delivery.error = None
        delivery.encrypted_code = None
    except (InvalidToken, UnicodeError, TypeError):
        delivery.status = "failed"
        delivery.error = "encrypted_payload_unavailable"
        delivery.encrypted_code = None
    except HTTPException:
        delivery.error = "smtp_handoff_failed"
        if delivery.attempts >= get_settings().email_max_delivery_attempts:
            delivery.status = "failed"
            delivery.encrypted_code = None
        else:
            delivery.status = "retrying"
            delivery.next_attempt_at = now + timedelta(seconds=min(120, 15 * 2 ** (delivery.attempts - 1)))
    await session.commit()
    return True


async def main():
    if get_settings().email_delivery_mode != "queued":
        raise RuntimeError("Email worker requires queued delivery mode")
    while True:
        try:
            async with SessionLocal() as session:
                worked = await process_delivery(session)
            await asyncio.sleep(0.25 if worked else 2)
        except Exception:
            logger.error("Email worker iteration failed; delivery details suppressed")
            await asyncio.sleep(5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
