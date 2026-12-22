"""Anchor a DPP snapshot hash on a public ledger and serve verification."""

import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.anchor import (
    AnchorNotConfigured,
    canonical_snapshot_hash,
    get_anchor_service,
)
from opendpp.auth import audit, operator
from opendpp.config import get_settings
from opendpp.db import get_session
from opendpp.models import AnchorProof, DPPRecord
from opendpp.models.operations import AnchorJob, User
from opendpp.passport_visibility import public_record_available

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/anchor", tags=["anchor"])


class AnchorProofOut(BaseModel):
    id: uuid.UUID
    chain: str
    snapshot_hash: str
    tx_hash: str
    block_number: int
    explorer_tx_url: str | None
    anchored_at: datetime


class AnchorVerificationOut(BaseModel):
    """Result of querying the chain directly with the current DPP hash.

    `current_snapshot_hash` is the hash of the DPP *right now*. `anchored` is
    True only if that exact hash has been recorded on-chain — which means
    no tampering has happened since the anchor was created.
    """

    chain: str
    current_snapshot_hash: str
    anchored: bool
    on_chain_timestamp: int
    matches_stored_proof: bool


class AnchorConfigOut(BaseModel):
    chain: str
    configured: bool
    contract_address: str | None
    expected_chain_id: int | None = None


class AnchorJobOut(BaseModel):
    id: uuid.UUID
    record_id: uuid.UUID
    status: str
    chain: str
    tx_hash: str | None
    attempts: int
    error: str | None
    proof_id: uuid.UUID | None

    model_config = {"from_attributes": True}


@router.get("/budget")
async def anchor_budget(response: Response, user: User = Depends(operator), session: AsyncSession = Depends(get_session)):
    from opendpp.anchor.budget import budget_status
    response.headers["Cache-Control"] = "private, no-store"
    return await budget_status(session)


@router.post("/{record_id}", response_model=AnchorJobOut, status_code=202)
async def enqueue(
    record_id: uuid.UUID,
    user: User = Depends(operator),
    session: AsyncSession = Depends(get_session),
):
    record = await session.get(DPPRecord, record_id, with_for_update=True)
    if not await public_record_available(session, record):
        raise HTTPException(404, "DPP record not found")
    service = get_anchor_service()
    if not service.contract_address:
        raise HTTPException(503, "Anchor contract not configured")
    snapshot = canonical_snapshot_hash(record.data)
    network = f"{service.chain_label}:{service.contract_address}"
    job = await session.scalar(
        select(AnchorJob).where(
            AnchorJob.record_id == record_id,
            AnchorJob.snapshot_hash == snapshot,
            AnchorJob.network == network,
        )
    )
    if job is None:
        job = AnchorJob(
            record_id=record_id, snapshot_hash=snapshot, network=network, chain=service.chain_label
        )
        session.add(job)
        await session.flush()
        audit(session, user, "anchor_queued", str(job.id), {"record_id": str(record_id)})
        await session.commit()
    return job


@router.get("/jobs/{job_id}", response_model=AnchorJobOut)
async def get_job(
    job_id: uuid.UUID, user: User = Depends(operator), session: AsyncSession = Depends(get_session)
):
    job = await session.get(AnchorJob, job_id)
    if job is None:
        raise HTTPException(404, "Anchor job not found")
    return job


@router.get("/{record_id}/jobs", response_model=list[AnchorJobOut])
async def list_jobs(
    record_id: uuid.UUID,
    user: User = Depends(operator),
    session: AsyncSession = Depends(get_session),
):
    return list(
        await session.scalars(
            select(AnchorJob)
            .where(AnchorJob.record_id == record_id)
            .order_by(AnchorJob.created_at.desc())
            .limit(25)
        )
    )


@router.post("/jobs/{job_id}/retry", response_model=AnchorJobOut)
async def retry_job(
    job_id: uuid.UUID, user: User = Depends(operator), session: AsyncSession = Depends(get_session)
):
    job = await session.get(AnchorJob, job_id, with_for_update=True)
    if job is None:
        raise HTTPException(404, "Anchor job not found")
    if job.status == "failed":
        job.status = "prepared" if job.raw_transaction else "queued"
        job.attempts = 0
        job.next_attempt_at = None
        job.error = None
        audit(session, user, "anchor_retried", str(job.id))
        await session.commit()
    return job


@router.get("/config", response_model=AnchorConfigOut)
async def anchor_config() -> AnchorConfigOut:
    service = get_anchor_service()
    return AnchorConfigOut(
        chain=service.chain_label,
        configured=bool(service.contract_address),
        contract_address=service.contract_address,
        expected_chain_id=get_settings().anchor_expected_chain_id or None,
    )


@router.get("/{record_id}/proof", response_model=list[AnchorProofOut])
async def list_proofs(
    record_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> list[AnchorProofOut]:
    record = await session.get(DPPRecord, record_id)
    if not await public_record_available(session, record):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "DPP record not found")

    rows = (
        (
            await session.execute(
                select(AnchorProof)
                .where(AnchorProof.dpp_record_id == record_id)
                .order_by(AnchorProof.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [_to_out(r) for r in rows]


@router.get("/{record_id}/verify", response_model=AnchorVerificationOut)
async def verify_anchor(
    record_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> AnchorVerificationOut:
    """Re-compute the DPP hash and query the contract directly.

    `matches_stored_proof` is True when the on-chain anchor matches a proof
    we already have in the DB — meaning the DPP hasn't been tampered with
    since anchoring.
    """
    record = await session.get(DPPRecord, record_id)
    if not await public_record_available(session, record):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "DPP record not found")

    current_hash = canonical_snapshot_hash(record.data)
    service = get_anchor_service()

    try:
        result = await run_in_threadpool(service.verify, current_hash)
    except AnchorNotConfigured as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"anchor service not configured: {exc}",
        ) from exc

    stored = (
        await session.execute(
            select(AnchorProof).where(
                AnchorProof.dpp_record_id == record_id,
                AnchorProof.snapshot_hash == current_hash,
            )
        )
    ).scalar_one_or_none()

    return AnchorVerificationOut(
        chain=result.chain,
        current_snapshot_hash="0x" + current_hash.hex(),
        anchored=result.anchored,
        on_chain_timestamp=result.on_chain_timestamp,
        matches_stored_proof=stored is not None and result.anchored,
    )


def _to_out(p: AnchorProof) -> AnchorProofOut:
    return AnchorProofOut(
        id=p.id,
        chain=p.chain,
        snapshot_hash="0x" + p.snapshot_hash.hex(),
        tx_hash=p.tx_hash,
        block_number=p.block_number,
        explorer_tx_url=p.explorer_tx_url,
        anchored_at=p.anchored_at,
    )
