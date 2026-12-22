"""On-chain snapshot-hash anchoring.

Reads the deployed contract address from the shared deployment artifact
(`/contracts/deployments/{chain}.json`, populated by the hardhat container
on startup) or from `ANCHOR_CONTRACT_ADDRESS` for production targets.

`anchor()` and `verify()` are sync — they're called from FastAPI handlers
via `run_in_threadpool` so the async loop stays unblocked.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from eth_account import Account
from eth_account._utils.legacy_transactions import Transaction
from web3 import Web3
from web3.exceptions import TransactionNotFound

from opendpp.anchor.abi import OPENDPP_ANCHOR_ABI
from opendpp.config import get_settings

logger = logging.getLogger(__name__)


def canonical_snapshot_hash(data: dict[str, Any]) -> bytes:
    """Return the 32-byte SHA-256 of the DPP data using a deterministic
    serialization (sorted keys, no whitespace, UTF-8). This is what gets
    anchored on-chain.
    """
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(canonical).digest()


@dataclass(frozen=True)
class AnchorReceipt:
    snapshot_hash: bytes
    tx_hash: str
    block_number: int
    anchored_at: datetime
    chain: str
    explorer_tx_url: str | None


@dataclass(frozen=True)
class AnchorVerification:
    snapshot_hash: bytes
    anchored: bool
    on_chain_timestamp: int  # 0 if not anchored
    chain: str


class AnchorNotConfigured(RuntimeError):
    """Raised when the anchor service is asked to do work without a
    deployed contract address or a signing key."""


class AnchorTransactionReverted(RuntimeError):
    """The chain mined a transaction with a failed receipt."""


class AnchorBudgetBlocked(RuntimeError):
    """An explicit signing policy rejected a new transaction."""


class AnchorService:
    def __init__(
        self,
        *,
        rpc_url: str,
        private_key: str | None,
        contract_address: str | None,
        chain_label: str,
        explorer_tx_template: str | None,
    ) -> None:
        self._rpc_url = rpc_url
        self._private_key = private_key
        self._contract_address = contract_address
        self._chain_label = chain_label
        self._explorer_tx_template = explorer_tx_template

    @property
    def chain_label(self) -> str:
        return self._chain_label

    @property
    def contract_address(self) -> str | None:
        return self._contract_address

    @property
    def configured(self) -> bool:
        return bool(self._private_key and self._contract_address)

    def checked_chain_id(self, w3) -> int:
        chain_id = int(w3.eth.chain_id)
        expected = get_settings().anchor_expected_chain_id
        if expected and chain_id != expected:
            raise AnchorNotConfigured("RPC chain ID does not match the configured network")
        return chain_id

    @property
    def local_fee_exempt(self) -> bool:
        settings = get_settings()
        return bool(settings.anchor_local_fee_exemption
                    and urlparse(self._rpc_url).hostname in {"hardhat", "localhost", "127.0.0.1", "::1"}
                    and self.checked_chain_id(self._w3()) == 31337)

    def wallet_health(self) -> tuple[int, int]:
        if not self.configured:
            raise AnchorNotConfigured("Worker signing key or contract is not configured")
        w3 = self._w3()
        chain_id = self.checked_chain_id(w3)
        return int(w3.eth.get_balance(Account.from_key(self._private_key).address)), chain_id

    def prepare(self, snapshot_hash: bytes) -> tuple[bytes, str, int]:
        if not self.local_fee_exempt:
            raise AnchorBudgetBlocked("Real transactions require persistent worker budget accounting")
        raw, tx_hash, nonce, _fee, _chain = self.prepare_budgeted(snapshot_hash, 0, local=True)
        return raw, tx_hash, nonce

    def prepare_budgeted(self, snapshot_hash: bytes, remaining_fee: int, *, local=False):
        if not self.configured:
            raise AnchorNotConfigured("Worker signing key or contract is not configured")
        settings = get_settings()
        if local and not self.local_fee_exempt:
            raise AnchorBudgetBlocked("Local fee exemption requires a loopback development chain")
        if not local and not all((settings.anchor_max_gas_price_wei, settings.anchor_max_transaction_fee_wei,
                                  settings.anchor_daily_transaction_limit, settings.anchor_daily_fee_budget_wei,
                                  settings.anchor_min_balance_wei)):
            raise AnchorBudgetBlocked("Anchor fee and balance limits are not configured")
        w3 = self._w3()
        account = Account.from_key(self._private_key)
        chain_id = self.checked_chain_id(w3)
        nonce = w3.eth.get_transaction_count(account.address, "pending")
        gas_price = int(w3.eth.gas_price)
        if local and chain_id != 31337:
            raise AnchorBudgetBlocked("Local exemption RPC chain changed during preparation")
        if not local and gas_price > settings.anchor_max_gas_price_wei:
            raise AnchorBudgetBlocked("Anchor gas price limit reached")
        tx = self._contract(w3).functions.anchor(snapshot_hash).build_transaction({
            "from": account.address, "nonce": nonce, "gasPrice": gas_price, "chainId": chain_id,
        })
        tx["gas"] = int(w3.eth.estimate_gas(tx))
        fee = tx["gas"] * gas_price
        balance = int(w3.eth.get_balance(account.address))
        if not local:
            if fee > settings.anchor_max_transaction_fee_wei:
                raise AnchorBudgetBlocked("Anchor single transaction fee limit reached")
            if fee > remaining_fee:
                raise AnchorBudgetBlocked("Anchor daily fee budget reached")
            if balance - fee < settings.anchor_min_balance_wei:
                raise AnchorBudgetBlocked("Anchor wallet balance reserve would be breached")
        signed = account.sign_transaction(tx)
        return bytes(signed.raw_transaction), Web3.to_hex(signed.hash), nonce, fee, chain_id

    def check_transaction_network(self, raw_transaction: bytes):
        # The worker signs EIP-155 legacy transactions only. Check before receipt lookup
        # and rebroadcast so changing an RPC cannot silently redirect an owned nonce.
        transaction = Transaction.from_bytes(raw_transaction)
        if transaction.v < 35 or (transaction.v - 35) // 2 != self.checked_chain_id(self._w3()):
            raise AnchorBudgetBlocked("Saved transaction chain differs from current RPC")

    def broadcast(self, raw_transaction: bytes):
        self.check_transaction_network(raw_transaction)
        return self._w3().eth.send_raw_transaction(raw_transaction)

    def receipt(self, snapshot_hash: bytes, tx_hash: str) -> AnchorReceipt | None:
        w3 = self._w3()
        self.checked_chain_id(w3)
        try:
            receipt = w3.eth.get_transaction_receipt(tx_hash)
        except TransactionNotFound:
            return None
        if receipt.status != 1:
            raise AnchorTransactionReverted("Transaction reverted on-chain")
        block = w3.eth.get_block(receipt.blockNumber)
        return AnchorReceipt(
            snapshot_hash,
            tx_hash,
            int(receipt.blockNumber),
            datetime.fromtimestamp(block.timestamp, tz=UTC),
            self.chain_label,
            self.explorer_url(tx_hash),
        )

    def _w3(self) -> Web3:
        return Web3(Web3.HTTPProvider(self._rpc_url, request_kwargs={"timeout": 30}))

    def _contract(self, w3: Web3):
        if not self._contract_address:
            raise AnchorNotConfigured("contract address is not configured")
        return w3.eth.contract(
            address=Web3.to_checksum_address(self._contract_address),
            abi=OPENDPP_ANCHOR_ABI,
        )

    def explorer_url(self, tx_hash: str) -> str | None:
        if not self._explorer_tx_template:
            return None
        return self._explorer_tx_template.replace("{tx}", tx_hash)

    def anchor(self, snapshot_hash: bytes) -> AnchorReceipt:
        """Synchronous signing is restricted to explicit local development."""
        raw, tx_hash, _nonce = self.prepare(snapshot_hash)
        w3 = self._w3()
        self.broadcast(raw)
        w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
        receipt = self.receipt(snapshot_hash, tx_hash)
        if receipt is None:
            raise RuntimeError("Anchor receipt unavailable")
        return receipt

    def verify(self, snapshot_hash: bytes) -> AnchorVerification:
        """Query the contract directly to confirm a hash is anchored.

        This is the path an external auditor would use — no OpenDPP DB
        involved, just the public chain.
        """
        w3 = self._w3()
        self.checked_chain_id(w3)
        contract = self._contract(w3)
        ts = contract.functions.anchoredAt(snapshot_hash).call()
        return AnchorVerification(
            snapshot_hash=snapshot_hash,
            anchored=bool(ts > 0),
            on_chain_timestamp=int(ts),
            chain=self._chain_label,
        )

    def tx_receipt_status(self, tx_hash: str) -> int | None:
        """1 = success, 0 = reverted, None = not found yet. Used by tests."""
        try:
            r = self._w3().eth.get_transaction_receipt(tx_hash)
        except TransactionNotFound:
            return None
        return int(r.status)


def _load_contract_address(settings) -> str | None:
    if settings.anchor_contract_address:
        return settings.anchor_contract_address
    path = Path(settings.anchor_deployment_path)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text()).get("address")
    except (OSError, json.JSONDecodeError):
        logger.exception("could not read anchor deployment artifact at %s", path)
        return None


@lru_cache
def get_anchor_service() -> AnchorService:
    settings = get_settings()
    rpc_url = settings.anchor_rpc_url
    if settings.anchor_rpc_url_file:
        try:
            rpc_url = settings.anchor_rpc_url_file.read_text().strip()
            if not rpc_url:
                raise ValueError
        except (OSError, ValueError, UnicodeError):
            raise AnchorNotConfigured("RPC secret file is unavailable or empty") from None
    return AnchorService(
        rpc_url=rpc_url,
        private_key=Path(settings.anchor_private_key_file).read_text().strip()
        if settings.anchor_private_key_file
        else settings.anchor_private_key,
        contract_address=_load_contract_address(settings),
        chain_label=settings.anchor_chain_label,
        explorer_tx_template=settings.anchor_explorer_tx_template or None,
    )
