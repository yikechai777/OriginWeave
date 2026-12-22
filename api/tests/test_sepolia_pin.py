from unittest.mock import Mock

import pytest

from opendpp.anchor.service import AnchorNotConfigured, AnchorService, get_anchor_service
from opendpp.config import get_settings


def test_sepolia_pin_rejects_mainnet_before_sign_or_contract_reads(monkeypatch):
    monkeypatch.setattr(get_settings(), "anchor_expected_chain_id", 11155111)
    service = AnchorService(rpc_url="https://rpc.invalid", private_key=None, contract_address="0x" + "1" * 40, chain_label="sepolia", explorer_tx_template=None)
    w3 = Mock()
    w3.eth.chain_id = 1
    service._w3 = lambda: w3
    with pytest.raises(AnchorNotConfigured, match="chain ID"):
        service.verify(bytes(32))
    with pytest.raises(AnchorNotConfigured, match="chain ID"):
        service.receipt(bytes(32), "0xtest")
    w3.eth.contract.assert_not_called()
    w3.eth.get_transaction_receipt.assert_not_called()
    w3.eth.chain_id = 11155111
    assert service.checked_chain_id(w3) == 11155111


def test_rpc_secret_is_loaded_without_exposing_value_in_errors(monkeypatch, tmp_path):
    settings = get_settings()
    path = tmp_path / "rpc_url"
    monkeypatch.setattr(settings, "anchor_rpc_url_file", path)
    get_anchor_service.cache_clear()
    try:
        with pytest.raises(AnchorNotConfigured, match="RPC secret file"):
            get_anchor_service()
        path.write_text("https://rpc.invalid/private-test-token\n")
        service = get_anchor_service()
        assert service._rpc_url == "https://rpc.invalid/private-test-token"
    finally:
        get_anchor_service.cache_clear()
