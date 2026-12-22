from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import UUID

import pytest
from eth_account import Account
from sqlalchemy import select

from opendpp.anchor import AnchorReceipt
from opendpp.anchor.budget import budget_status
from opendpp.anchor.service import AnchorBudgetBlocked, AnchorService, AnchorTransactionReverted
from opendpp.anchor.worker import process_job
from opendpp.config import get_settings
from opendpp.models.anchor_spend import AnchorSpend
from opendpp.models.operations import AnchorJob
from tests.test_anchor import seed_job


@pytest.fixture
def fee_settings(monkeypatch):
    settings = get_settings()
    for name, value in {
        "anchor_local_fee_exemption": False, "anchor_max_gas_price_wei": 100,
        "anchor_max_transaction_fee_wei": 500000, "anchor_daily_transaction_limit": 1,
        "anchor_daily_fee_budget_wei": 500000, "anchor_min_balance_wei": 100,
    }.items():
        monkeypatch.setattr(settings, name, value)
    return settings


@pytest.fixture
def signing_service():
    key = Account.create()
    service = AnchorService(rpc_url="https://rpc.invalid", private_key=key.key.hex(),
                            contract_address="0x" + "1" * 40, chain_label="test", explorer_tx_template=None)
    w3 = Mock()
    w3.eth.gas_price = 10
    w3.eth.chain_id = 1
    w3.eth.get_transaction_count.return_value = 3
    w3.eth.estimate_gas.return_value = 21000
    w3.eth.get_balance.return_value = 10**18
    contract = Mock()
    contract.functions.anchor.return_value.build_transaction.side_effect = lambda tx: {
        **tx, "to": "0x" + "1" * 40, "value": 0,
    }
    service._w3 = lambda: w3
    service._contract = lambda _: contract
    return service, w3


def test_real_signing_checks_price_fee_budget_and_balance_before_signature(
    signing_service, fee_settings, monkeypatch
):
    service, w3 = signing_service
    for name, value, message in [
        ("anchor_max_gas_price_wei", 9, "gas price"),
        ("anchor_max_transaction_fee_wei", 209999, "single transaction"),
        ("anchor_min_balance_wei", 10**18, "balance reserve"),
        ("anchor_daily_fee_budget_wei", 0, "not configured"),
    ]:
        original = getattr(fee_settings, name)
        monkeypatch.setattr(fee_settings, name, value)
        with pytest.raises(AnchorBudgetBlocked, match=message):
            service.prepare_budgeted(b"x" * 32, 500000)
        monkeypatch.setattr(fee_settings, name, original)
    with pytest.raises(AnchorBudgetBlocked, match="daily fee"):
        service.prepare_budgeted(b"x" * 32, 209999)
    raw, _hash, nonce, fee, chain = service.prepare_budgeted(b"x" * 32, 500000)
    assert (nonce, fee, chain) == (3, 210000, 1)
    service.check_transaction_network(raw)
    w3.eth.chain_id = 2
    with pytest.raises(AnchorBudgetBlocked, match="chain differs"):
        service.broadcast(raw)
    w3.eth.send_raw_transaction.assert_not_called()


def test_local_exemption_requires_explicit_flag_loopback_and_development_chain(signing_service, fee_settings):
    service, w3 = signing_service
    fee_settings.anchor_local_fee_exemption = True
    w3.eth.chain_id = 31337
    assert not service.local_fee_exempt
    service._rpc_url = "http://hardhat:8545"
    assert service.local_fee_exempt
    w3.eth.chain_id = 1
    assert not service.local_fee_exempt
    with pytest.raises(AnchorBudgetBlocked):
        service.prepare(b"x" * 32)


async def test_persistent_fee_reservation_and_daily_count_do_not_reset_on_restart(
    client, textile_dpp_data, session_factory, fee_settings
):
    record, out, service = await seed_job(client, textile_dpp_data)
    service.local_fee_exempt = False
    service.prepare_budgeted.return_value = (b"signed", "0xspent", 8, 210000, 1)
    service.receipt.return_value = None
    async with session_factory() as session:
        await process_job(session, service)
        reservations = list(await session.scalars(select(AnchorSpend)))
        assert len(reservations) == 1 and int(reservations[0].fee_wei) == 210000
    # A restart rebroadcasts the same signed transaction; it does not reserve twice.
    async with session_factory() as session:
        await process_job(session, service)
    service.receipt.return_value = AnchorReceipt(b"x" * 32, "0xspent", 1, datetime.now(UTC), "local", None)
    async with session_factory() as session:
        first = await session.get(AnchorJob, UUID(out["id"]))
        first.next_attempt_at = None
        await session.commit()
        await process_job(session, service)
        session.add(AnchorJob(record_id=UUID(record["id"]), snapshot_hash=b"new".ljust(32, b"x"),
                              network="local:0xcontract", chain="local"))
        await session.commit()
    async with session_factory() as session:
        await process_job(session, service)
        rows = list(await session.scalars(select(AnchorSpend)))
        assert len(rows) == 1
        waiting = await session.scalar(select(AnchorJob).where(AnchorJob.status == "queued"))
        assert "daily transaction limit" in waiting.error
        state = await budget_status(session)
        assert state["signed_transactions"] == 1 and state["reserved_fee_wei"] == "210000"
        assert state["daily_limit_reached"]
    service.prepare_budgeted.assert_called_once()
    service.broadcast.assert_called_once_with(b"signed")


async def test_unconfigured_real_policy_blocks_before_signing(client, textile_dpp_data, session_factory, fee_settings):
    _record, out, service = await seed_job(client, textile_dpp_data)
    service.local_fee_exempt = False
    fee_settings.anchor_daily_fee_budget_wei = 0
    async with session_factory() as session:
        await process_job(session, service)
        job = await session.get(AnchorJob, UUID(out["id"]))
        assert job.status == "queued" and job.raw_transaction is None
        assert "not configured" in job.error
    service.prepare_budgeted.assert_not_called()
    service.broadcast.assert_not_called()


async def test_reverted_attempt_retains_budget_and_cannot_retry_past_limit(
    client, textile_dpp_data, session_factory, fee_settings
):
    _record, out, service = await seed_job(client, textile_dpp_data)
    service.local_fee_exempt = False
    service.prepare_budgeted.return_value = (b"signed", "0xreverted-spend", 9, 210000, 1)
    async with session_factory() as session:
        await process_job(session, service)
    service.receipt.side_effect = AnchorTransactionReverted("reverted")
    async with session_factory() as session:
        await process_job(session, service)
    assert (await client.post(f"/api/anchor/jobs/{out['id']}/retry")).status_code == 200
    async with session_factory() as session:
        await process_job(session, service)
        assert len(list(await session.scalars(select(AnchorSpend)))) == 1
        row = await session.get(AnchorJob, UUID(out["id"]))
        assert row.status == "queued" and row.raw_transaction is None
        assert "daily transaction limit" in row.error
    service.prepare_budgeted.assert_called_once()


async def test_budget_status_has_no_secrets_and_wallet_health_is_fresh(client, session_factory, fee_settings, monkeypatch):
    from opendpp.anchor.budget import refresh_wallet_health
    service = Mock(chain_label="test", contract_address="0xcontract")
    service.wallet_health.return_value = (99, 1)
    monkeypatch.setattr("opendpp.anchor.get_anchor_service", lambda: service)
    async with session_factory() as session:
        await refresh_wallet_health(session, service)
        await refresh_wallet_health(session, service)
    service.wallet_health.assert_called_once()
    response = await client.get("/api/anchor/budget")
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    assert response.json()["balance_low"] and response.json()["wallet_available"]
    assert response.json()["balance_wei"] == "99"
    assert "private_key" not in response.text and "rpc_url" not in response.text
