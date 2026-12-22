import unittest
from scripts.check_sepolia import check


class SepoliaReadOnlyTest(unittest.TestCase):
    def test_wrong_chain_rejected_before_wallet_or_contract_requests(self):
        calls = []
        def rpc(method, params):
            calls.append(method)
            return "0x1"
        with self.assertRaises(ValueError):
            check("https://rpc.invalid/private", "0x" + "1" * 40, call=rpc)
        self.assertEqual(calls, ["eth_chainId"])

    def test_exact_integer_results_and_empty_contract(self):
        replies = {"eth_chainId": hex(11155111), "eth_gasPrice": hex(100000000000000003), "eth_getCode": "0x608060", "eth_getBalance": hex(100000000000000000003)}
        result = check("https://rpc.invalid/private", "0x" + "1" * 40, "0x" + "2" * 40, lambda method, params: replies[method])
        self.assertEqual(result["wallet_balance_wei"], "100000000000000000003")
        self.assertEqual(result["gas_price_wei"], "100000000000000003")
        self.assertNotIn("private", str(result))
        replies["eth_getCode"] = "0x"
        with self.assertRaises(ValueError):
            check("https://rpc.invalid", "0x" + "1" * 40, call=lambda method, params: replies[method])
