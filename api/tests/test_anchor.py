from datetime import UTC, datetime
from unittest.mock import Mock, patch

from sqlalchemy import select

from opendpp.anchor import AnchorReceipt, canonical_snapshot_hash
from opendpp.anchor.service import AnchorTransactionReverted
from opendpp.anchor.worker import process_job
from opendpp.models import AnchorProof
from opendpp.models.operations import AnchorJob


def test_canonical_hash_stable_and_changes_with_content():
    assert canonical_snapshot_hash({"a": 1, "b": 2}) == canonical_snapshot_hash({"b": 2, "a": 1})
    assert canonical_snapshot_hash({"a": 1}) != canonical_snapshot_hash({"a": 2})
    assert len(canonical_snapshot_hash({"name": "تي شيرت"})) == 32


async def seed_job(client, data):
    product = (
        await client.post(
            "/api/products", json={"gtin": data["identification"]["gtin"], "name": "Test"}
        )
    ).json()
    record = (
        await client.post(
            "/api/dpp",
            json={
                "product_id": product["id"],
                "lot": data["identification"].get("lot"),
                "data": data,
            },
        )
    ).json()
    service = Mock(chain_label="local", contract_address="0xcontract", local_fee_exempt=True)
    with patch("opendpp.routers.anchor.get_anchor_service", return_value=service):
        response = await client.post("/api/anchor/" + record["id"])
        repeated = await client.post("/api/anchor/" + record["id"])
    assert response.status_code == 202
    assert repeated.json()["id"] == response.json()["id"]
    return record, response.json(), service


async def test_job_restart_recovers_receipt_without_another_transaction(
    client, textile_dpp_data, session_factory
):
    _, out, service = await seed_job(client, textile_dpp_data)
    service.prepare.return_value = (b"signed-transaction", "0xabc", 7)
    service.receipt.return_value = None
    # Simulate a successful network broadcast with a lost RPC response.
    service.broadcast.side_effect = TimeoutError()
    async with session_factory() as session:
        await process_job(session, service)
    async with session_factory() as session:
        await process_job(session, service)
    service.prepare.assert_called_once()
    from uuid import UUID

    async with session_factory() as session:
        job = await session.get(AnchorJob, UUID(out["id"]))
        assert job.raw_transaction == b"signed-transaction"
        assert job.status == "prepared"
        job.next_attempt_at = None
        await session.commit()
    service.receipt.return_value = AnchorReceipt(
        canonical_snapshot_hash(textile_dpp_data), "0xabc", 10, datetime.now(UTC), "local", None
    )
    async with session_factory() as session:
        await process_job(session, service)
    # Restarting again must neither broadcast nor create a second proof.
    async with session_factory() as session:
        await process_job(session, service)
        proofs = list(await session.scalars(select(AnchorProof)))
        assert len(proofs) == 1
        job = await session.get(AnchorJob, UUID(out["id"]))
        assert job.status == "confirmed" and job.proof_id == proofs[0].id
    service.broadcast.assert_called_once()


async def test_job_db_failure_after_receipt_can_recover(
    client, textile_dpp_data, session_factory, monkeypatch
):
    _, out, service = await seed_job(client, textile_dpp_data)
    service.prepare.return_value = (b"raw", "0xdbfail", 0)
    service.receipt.return_value = AnchorReceipt(
        canonical_snapshot_hash(textile_dpp_data), "0xdbfail", 1, datetime.now(UTC), "local", None
    )
    async with session_factory() as session:
        await process_job(session, service)
    from uuid import UUID

    async with session_factory() as session:
        original = session.flush

        async def broken_flush(*args, **kwargs):
            monkeypatch.setattr(session, "flush", original)
            raise RuntimeError("database unavailable after chain confirmation")

        monkeypatch.setattr(session, "flush", broken_flush)
        # Rollback must leave the saved transaction available for a new session.
        await process_job(session, service)
        monkeypatch.setattr(session, "flush", original)
    async with session_factory() as session:
        job = await session.get(AnchorJob, UUID(out["id"]))
        job.next_attempt_at = None
        await session.commit()
    async with session_factory() as session:
        await process_job(session, service)
        job = await session.get(AnchorJob, UUID(out["id"]))
        assert job.status == "confirmed"
    service.prepare.assert_called_once()
    service.broadcast.assert_not_called()


async def test_anchor_config_contains_no_signing_secret(client):
    with patch("opendpp.routers.anchor.get_anchor_service") as get_service:
        get_service.return_value.chain_label = "local"
        get_service.return_value.contract_address = "0xcontract"
        response = await client.get("/api/anchor/config")
    assert response.json() == {
        "chain": "local",
        "configured": True,
        "contract_address": "0xcontract",
        "expected_chain_id": None,
    }


async def test_reverted_transaction_can_be_retried_with_new_nonce(
    client, textile_dpp_data, session_factory
):
    _, out, service = await seed_job(client, textile_dpp_data)
    service.prepare.return_value = (b"raw", "0xreverted", 1)
    async with session_factory() as session:
        await process_job(session, service)
    service.receipt.side_effect = AnchorTransactionReverted("reverted")
    async with session_factory() as session:
        await process_job(session, service)
    response = await client.get("/api/anchor/jobs/" + out["id"])
    assert response.json()["status"] == "failed"
    assert (await client.post("/api/anchor/jobs/" + out["id"] + "/retry")).json()[
        "status"
    ] == "queued"
    service.prepare.return_value = (b"new-raw", "0xnew", 2)
    async with session_factory() as session:
        await process_job(session, service)
    from uuid import UUID

    async with session_factory() as session:
        job = await session.get(AnchorJob, UUID(out["id"]))
        assert job.nonce == 2 and job.tx_hash == "0xnew"
