"""UTC-day conservative fee reservations, retained even after revert or timeout."""
from datetime import UTC, datetime, timedelta

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select

from opendpp.config import get_settings
from opendpp.models.anchor_spend import AnchorSpend, AnchorWalletHealth


async def spent_today(session, now):
    count, total = (await session.execute(select(func.count(), func.coalesce(func.sum(AnchorSpend.fee_wei), 0)).where(
        AnchorSpend.created_at >= now.replace(hour=0, minute=0, second=0, microsecond=0)
    ))).one()
    return int(count), int(total)


async def refresh_wallet_health(session, service):
    network = f"{service.chain_label}:{service.contract_address}"
    row = await session.get(AnchorWalletHealth, network)
    now = datetime.now(UTC)
    if row and row.checked_at.replace(tzinfo=UTC) > now - timedelta(seconds=60):
        return
    if row is None:
        row = AnchorWalletHealth(network=network, checked_at=now, available=False)
        session.add(row)
    try:
        balance, chain_id = await run_in_threadpool(service.wallet_health)
        row.balance_wei, row.chain_id, row.available = balance, chain_id, True
    except Exception:
        row.available = False
    row.checked_at = now
    await session.commit()


async def budget_status(session):
    from opendpp.anchor import get_anchor_service
    settings = get_settings()
    service = get_anchor_service()
    now = datetime.now(UTC)
    count, total = await spent_today(session, now)
    row = await session.get(AnchorWalletHealth, f"{service.chain_label}:{service.contract_address}")
    limits = {
        "max_gas_price_wei": settings.anchor_max_gas_price_wei,
        "max_transaction_fee_wei": settings.anchor_max_transaction_fee_wei,
        "daily_transaction_limit": settings.anchor_daily_transaction_limit,
        "daily_fee_budget_wei": settings.anchor_daily_fee_budget_wei,
        "min_balance_wei": settings.anchor_min_balance_wei,
    }
    fresh = bool(row and row.checked_at.replace(tzinfo=UTC) > now - timedelta(seconds=180))
    balance = int(row.balance_wei) if row and row.balance_wei is not None else None
    return {
        "day": now.date().isoformat(), "accounting": "signed_maximum_fee_reservations_not_actual_gas_spend",
        "limits_configured": all(limits.values()), "limits": {**limits,
            "max_gas_price_wei": str(limits["max_gas_price_wei"]),
            "max_transaction_fee_wei": str(limits["max_transaction_fee_wei"]),
            "daily_fee_budget_wei": str(limits["daily_fee_budget_wei"]),
            "min_balance_wei": str(limits["min_balance_wei"])},
        "signed_transactions": count, "reserved_fee_wei": str(total),
        "balance_wei": str(balance) if balance is not None else None,
        "wallet_available": bool(row and row.available and fresh),
        "wallet_checked_at": row.checked_at.isoformat() if row else None,
        "balance_low": bool(balance is not None and balance < settings.anchor_min_balance_wei),
        "daily_limit_reached": bool((settings.anchor_daily_transaction_limit > 0 and count >= settings.anchor_daily_transaction_limit)
                                    or (settings.anchor_daily_fee_budget_wei > 0 and total >= settings.anchor_daily_fee_budget_wei)),
    }
