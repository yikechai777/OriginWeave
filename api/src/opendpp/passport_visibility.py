"""Public visibility follows the latest released version, including withdrawals."""

from sqlalchemy import exists, select
from sqlalchemy.orm import aliased

from opendpp.models import DPPRecord


def public_record_conditions():
    newer = aliased(DPPRecord)
    return (
        DPPRecord.status == "published",
        ~exists().where(
            newer.product_id == DPPRecord.product_id,
            newer.lot.is_not_distinct_from(DPPRecord.lot),
            newer.serial.is_not_distinct_from(DPPRecord.serial),
            newer.status.in_(("published", "withdrawn")),
            newer.version > DPPRecord.version,
        ),
    )


async def latest_release(session, record):
    return await session.scalar(
        select(DPPRecord)
        .where(
            DPPRecord.product_id == record.product_id,
            DPPRecord.lot.is_not_distinct_from(record.lot),
            DPPRecord.serial.is_not_distinct_from(record.serial),
            DPPRecord.status.in_(("published", "withdrawn")),
        )
        .order_by(DPPRecord.version.desc())
        .limit(1)
    )


async def public_record_available(session, record):
    if record is None or record.status != "published":
        return False
    latest = await latest_release(session, record)
    return latest is not None and latest.status == "published"


def withdrawal_notice(record, latest=None):
    latest = latest or record
    return {
        "id": str(record.id),
        "status": "withdrawn",
        "version": record.version,
        "withdrawal_record_id": str(latest.id),
        "withdrawal_reason": latest.withdrawal_reason,
        "withdrawn_at": latest.withdrawn_at.isoformat() if latest.withdrawn_at else None,
        "withdrawn_by": str(latest.withdrawn_by) if latest.withdrawn_by else None,
    }


async def withdraw_product_for_transfer(session, product, old_owner_id, reviewer, reason):
    from datetime import UTC, datetime

    from opendpp.auth import audit

    records = list(
        await session.scalars(
            select(DPPRecord).where(DPPRecord.product_id == product.id).with_for_update()
        )
    )
    for record in records:
        if record.status == "published":
            record.status = "withdrawn"
            record.withdrawal_reason = reason
            record.withdrawn_at = datetime.now(UTC)
            record.withdrawn_by = reviewer.id
            record.edit_revision += 1
            audit(
                session,
                reviewer,
                "passport_withdrawn_for_transfer",
                str(record.id),
                {
                    "previous_owner_id": str(old_owner_id) if old_owner_id else None,
                    "reason": reason,
                },
            )
        elif record.status in ("draft", "discarded"):
            if record.private_owner_id is None:
                record.private_owner_id = old_owner_id
            if record.status == "discarded":
                continue
            record.status = "discarded"
            record.edit_revision += 1
            audit(
                session,
                reviewer,
                "draft_discarded_for_transfer",
                str(record.id),
                {
                    "previous_owner_id": str(old_owner_id) if old_owner_id else None,
                    "reason": reason,
                },
            )
