import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from opendpp.db import Base


class AnchorSpend(Base):
    __tablename__ = "anchor_spend"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("anchor_jobs.id"), index=True)
    tx_hash: Mapped[str] = mapped_column(String(80), unique=True)
    fee_wei: Mapped[int] = mapped_column(Numeric(78, 0))
    chain_id: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class AnchorWalletHealth(Base):
    __tablename__ = "anchor_wallet_health"
    network: Mapped[str] = mapped_column(String(256), primary_key=True)
    balance_wei: Mapped[int | None] = mapped_column(Numeric(78, 0))
    chain_id: Mapped[int | None] = mapped_column(BigInteger)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    available: Mapped[bool] = mapped_column(default=False)
