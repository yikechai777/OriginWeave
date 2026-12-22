"""Durable single-wallet worker. Run separately from the API."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import case, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.anchor import get_anchor_service
from opendpp.anchor.budget import refresh_wallet_health, spent_today
from opendpp.anchor.service import AnchorBudgetBlocked, AnchorTransactionReverted
from opendpp.config import get_settings
from opendpp.db import engine
from opendpp.models import AnchorProof
from opendpp.models.anchor_spend import AnchorSpend
from opendpp.models.operations import AnchorJob, AuditEvent

logger = logging.getLogger(__name__)
WALLET_LOCK = 1182026


async def process_job(session: AsyncSession, service) -> bool:
    job = await session.scalar(
        select(AnchorJob)
        .where(AnchorJob.status.in_(["queued", "prepared", "submitted"]))
        .order_by(
            case((AnchorJob.raw_transaction.is_not(None), 0), else_=1),
            AnchorJob.created_at,
            AnchorJob.id,
        )
        .limit(1)
        .with_for_update()
    )
    if job is None:
        return False
    if job.network != f"{service.chain_label}:{service.contract_address}":
        # A prepared transaction owns its nonce until it is reconciled.
        # Keep the wallet queue blocked on it if configuration changes.
        if job.raw_transaction is None:
            job.status = "failed"
        job.error = "Worker network differs from queued job"
        await session.commit()
        return True
    now = datetime.now(UTC)
    if job.next_attempt_at and job.next_attempt_at.replace(tzinfo=UTC) > now:
        return False
    job_id = job.id
    try:
        if job.raw_transaction is None:
            legacy = await session.scalar(
                select(AnchorProof)
                .where(
                    AnchorProof.dpp_record_id == job.record_id,
                    AnchorProof.snapshot_hash == job.snapshot_hash,
                    AnchorProof.chain == job.chain,
                )
                .limit(1)
            )
            if legacy:
                receipt = await run_in_threadpool(
                    service.receipt, job.snapshot_hash, legacy.tx_hash
                )
                if receipt is not None:
                    job.proof_id, job.tx_hash, job.status = legacy.id, legacy.tx_hash, "confirmed"
                    job.error = None
                    await session.commit()
                    return True
            if service.local_fee_exempt is True:
                raw, tx_hash, nonce = await run_in_threadpool(service.prepare, job.snapshot_hash)
            else:
                settings = get_settings()
                if session.bind.dialect.name == "postgresql":
                    await session.execute(text("SELECT pg_advisory_xact_lock(1292026)"))
                count, total = await spent_today(session, now)
                if settings.anchor_daily_transaction_limit <= 0 or settings.anchor_daily_fee_budget_wei <= 0:
                    raise AnchorBudgetBlocked("Anchor daily budget is not configured")
                if count >= settings.anchor_daily_transaction_limit:
                    raise AnchorBudgetBlocked("Anchor daily transaction limit reached")
                raw, tx_hash, nonce, fee, chain_id = await run_in_threadpool(
                    service.prepare_budgeted, job.snapshot_hash, settings.anchor_daily_fee_budget_wei - total
                )
                session.add(AnchorSpend(job_id=job.id, tx_hash=tx_hash, fee_wei=fee, chain_id=chain_id, created_at=now))
            job.raw_transaction, job.tx_hash, job.nonce = raw, tx_hash, nonce
            job.status = "prepared"
            job.error = None
            # Commit before broadcasting. A restart always reuses this exact transaction.
            await session.commit()
            return True
        await run_in_threadpool(service.check_transaction_network, job.raw_transaction)
        receipt = await run_in_threadpool(service.receipt, job.snapshot_hash, job.tx_hash)
        if receipt is not None:
            proof = await session.scalar(
                select(AnchorProof).where(AnchorProof.tx_hash == job.tx_hash)
            )
            if proof is None:
                proof = AnchorProof(
                    dpp_record_id=job.record_id,
                    chain=receipt.chain,
                    snapshot_hash=job.snapshot_hash,
                    tx_hash=receipt.tx_hash,
                    block_number=receipt.block_number,
                    explorer_tx_url=receipt.explorer_tx_url,
                    anchored_at=receipt.anchored_at,
                )
                session.add(proof)
                await session.flush()
            job.proof_id = proof.id
            job.status = "confirmed"
            job.error = None
            session.add(
                AuditEvent(
                    actor_name="anchor-worker",
                    action="anchor_confirmed",
                    resource_id=str(job.id),
                    details={"tx_hash": job.tx_hash},
                )
            )
        else:
            await run_in_threadpool(service.broadcast, job.raw_transaction)
            job.status = "submitted"
            job.next_attempt_at = now + timedelta(seconds=3)
            job.error = None
        await session.commit()
    except AnchorBudgetBlocked as exc:
        await session.rollback()
        job = await session.get(AnchorJob, job_id, with_for_update=True)
        # A saved signed transaction keeps its nonce. Policy blocks on queued
        # work never discard or replace a previously signed transaction.
        job.error = str(exc)
        job.next_attempt_at = now + timedelta(seconds=60)
        await session.commit()
    except AnchorTransactionReverted:
        await session.rollback()
        job = await session.get(AnchorJob, job_id, with_for_update=True)
        job.status = "failed"
        job.raw_transaction = None
        job.nonce = None
        job.error = "The transaction was mined but reverted. Review the contract and retry."
        session.add(
            AuditEvent(
                actor_name="anchor-worker",
                action="anchor_reverted",
                resource_id=str(job.id),
                details={"tx_hash": job.tx_hash},
            )
        )
        await session.commit()
    except Exception:
        await session.rollback()
        job = await session.get(AnchorJob, job_id, with_for_update=True)
        job.attempts += 1
        job.error = "Transaction processing failed. The worker will retry the saved transaction."
        if job.raw_transaction is None and job.attempts >= 5:
            job.status = "failed"
            job.error = (
                "Transaction preparation failed after 5 attempts. Check signer and RPC, then retry."
            )
        job.next_attempt_at = now + timedelta(seconds=min(60, 2 ** min(job.attempts, 6)))
        await session.commit()
        logger.error("Anchor job %s failed; RPC exception details suppressed", job_id)
    return True


async def tick():
    async with engine.connect() as connection:
        if connection.dialect.name != "postgresql":
            raise RuntimeError("The production anchor worker requires PostgreSQL advisory locks")
        acquired = await connection.scalar(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": WALLET_LOCK}
        )
        await connection.commit()
        if not acquired:
            return
        try:
            async with AsyncSession(bind=connection, expire_on_commit=False) as session:
                service = get_anchor_service()
                await refresh_wallet_health(session, service)
                await process_job(session, service)
        finally:
            await connection.rollback()
            await connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": WALLET_LOCK})
            await connection.commit()


async def main():
    while True:
        try:
            await tick()
        except Exception:
            logger.error("Anchor worker iteration failed; RPC exception details suppressed")
        await asyncio.sleep(2)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
