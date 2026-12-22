"""Read-only Sepolia RPC, bytecode and public-wallet checks. Never signs transactions."""
import argparse
import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


def check(rpc_url, contract=None, wallet=None, call=None):
    url = urlsplit(rpc_url)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment or any(c.isspace() for c in rpc_url):
        raise ValueError("Provide a protected HTTPS RPC endpoint")
    for address in (contract, wallet):
        if address is not None and not re.fullmatch(r"0x[0-9a-fA-F]{40}", address):
            raise ValueError("Use the exact public Ethereum address")

    def request(method, params):
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        query = urllib.request.Request(rpc_url, data=payload, headers={"Content-Type": "application/json"})
        # Do not forward an RPC URL's credentials to a redirect target.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args):
                return None
        with urllib.request.build_opener(NoRedirect()).open(query, timeout=15) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError("Oversized RPC response")
        data = json.loads(raw)
        if data.get("id") != 1 or "error" in data:
            raise ValueError("RPC request failed")
        return data["result"]

    rpc = call or request
    chain_id = int(rpc("eth_chainId", []), 16)
    if chain_id != 11155111:
        raise ValueError("RPC is not Ethereum Sepolia")
    result = {"chain_id": chain_id, "gas_price_wei": str(int(rpc("eth_gasPrice", []), 16)),
              "contract_check": "not_requested", "wallet_check": "not_requested"}
    if contract:
        code = rpc("eth_getCode", [contract, "latest"])
        if not isinstance(code, str) or not re.fullmatch(r"0x(?:[0-9a-fA-F]{2})+", code) or set(code[2:]) == {"0"}:
            raise ValueError("Contract address has no deployed bytecode")
        result.update(contract_address=contract, contract_check="bytecode_present")
    if wallet:
        result.update(wallet_address=wallet, wallet_balance_wei=str(int(rpc("eth_getBalance", [wallet, "latest"]), 16)), wallet_check="balance_read")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpc-file", type=Path, required=True)
    parser.add_argument("--contract")
    parser.add_argument("--wallet")
    args = parser.parse_args()
    try:
        result = check(args.rpc_file.read_text().strip(), args.contract, args.wallet)
    except Exception as error:
        print(f"Sepolia read-only check failed ({type(error).__name__}); RPC details are suppressed.")
        return 1
    print(json.dumps(result, indent=2))
    print("Read-only checks completed. No contract deployment or anchor transaction was performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
