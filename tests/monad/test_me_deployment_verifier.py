"""Read-only verification of an ME testnet TestUSD + budget executor deployment."""
from __future__ import annotations

from eth_abi import encode
from eth_utils import keccak
import pytest

from scripts.metaearth.verify_deployment import domain_separator, verify_deployment

OWNER = "0x" + "a1" * 20
TOKEN = "0x" + "11" * 20
EXECUTOR = "0x" + "22" * 20
TOKEN_TX = "0x" + "33" * 32
EXECUTOR_TX = "0x" + "44" * 32
SUPPLY = 1_000_000_000_000
TRAILER = "a164736f6c6343000818000a"
PARIS_CODE = "0x6080604052" + TRAILER


def _selector(signature):
    return "0x" + keccak(text=signature)[:4].hex()


class FakeEvm:
    def __init__(self):
        self.calls = {
            (TOKEN, _selector("symbol()")): "0x" + encode(["string"], ["TestUSD"]).hex(),
            (TOKEN, _selector("decimals()")): "0x" + encode(["uint8"], [6]).hex(),
            (TOKEN, _selector("totalSupply()")): "0x" + encode(["uint256"], [SUPPLY]).hex(),
            (TOKEN, _selector("balanceOf(address)") + "00" * 12 + OWNER[2:]): "0x" + encode(["uint256"], [SUPPLY]).hex(),
            (EXECUTOR, _selector("TOKEN()")): "0x" + encode(["address"], [TOKEN]).hex(),
            (EXECUTOR, _selector("EXECUTION_CHAIN_ID()")): "0x" + encode(["uint256"], [400]).hex(),
            (EXECUTOR, _selector("DOMAIN_SEPARATOR()")): "0x" + domain_separator(400, EXECUTOR).hex(),
        }
        self.code = {TOKEN: PARIS_CODE, EXECUTOR: PARIS_CODE}
        self.receipts = {
            TOKEN_TX: dict(status="0x1", contractAddress=TOKEN, blockNumber="0x2a", blockHash="0x" + "aa" * 32),
            EXECUTOR_TX: dict(status="0x1", contractAddress=EXECUTOR, blockNumber="0x2b", blockHash="0x" + "bb" * 32),
        }

    def check_chain(self, chain_id):
        assert chain_id == 400

    def call(self, method, params):
        if method == "eth_call":
            return self.calls[(params[0]["to"], params[0]["data"])]
        if method == "eth_getCode":
            return self.code[params[0]]
        if method == "eth_getTransactionReceipt":
            return self.receipts.get(params[0])
        raise AssertionError(method)


class FakeComet:
    def __init__(self, *, failed=(), block_hashes=None, canonical=True):
        self.failed = set(failed)
        self.block_hashes = block_hashes or {42: "AA" * 32, 43: "BB" * 32}
        self.canonical = canonical

    def get(self, path, params):
        if path == "tx_search":
            tx_hash = params["query"].split("'")[1]
            attrs = [{"key": "ethereumTxHash", "value": tx_hash}]
            if tx_hash in self.failed:
                attrs.append({"key": "ethereumTxFailed", "value": "reverted"})
            height = 42 if tx_hash == TOKEN_TX else 43
            return {"txs": [{"height": str(height), "tx_result": {"code": 0, "events": [
                {"type": "ethereum_tx", "attributes": attrs}]}}]}
        height = int(params["height"])
        if path == "block":
            return {"block_id": {"hash": self.block_hashes[height]}, "block": {"header": {"height": str(height)}}}
        if path == "commit":
            return {"canonical": self.canonical}
        raise AssertionError(path)


def _verify(evm=None, comet=None):
    return verify_deployment(
        evm_rpc_url="http://118.175.0.249:8545", cometbft_rpc_url="https://beta-hub-26657.explorer-testnet.me",
        token=TOKEN, executor=EXECUTOR, owner=OWNER, supply=SUPPLY,
        token_tx=TOKEN_TX, executor_tx=EXECUTOR_TX, evm=evm or FakeEvm(), comet=comet or FakeComet())


def test_verified_deployment_reports_cross_checked_evidence():
    result = _verify()
    assert result["status"] == "verified"
    assert result["chain_id"] == 400
    assert result["token"] == {"address": TOKEN, "symbol": "TestUSD", "decimals": 6,
                               "total_supply_atomic": str(SUPPLY), "owner_balance_atomic": str(SUPPLY)}
    assert result["executor"]["domain_separator_matches"] is True
    assert [tx["block_number"] for tx in result["deployment_transactions"]] == [42, 43]
    assert result["broadcast"] is False


def test_missing_receipt_or_uncommitted_block_is_pending():
    evm = FakeEvm()
    del evm.receipts[EXECUTOR_TX]
    assert _verify(evm=evm)["status"] == "pending"
    assert _verify(comet=FakeComet(canonical=False))["status"] == "pending"


def _broken(changes):
    evm = FakeEvm()
    for (table, key), value in changes.items():
        getattr(evm, table)[key] = value
    return evm


@pytest.mark.parametrize("evm,comet", [
    (_broken({("code", EXECUTOR): "0x5f5f" + TRAILER}), None),             # post-Paris opcode
    (_broken({("code", TOKEN): "0x"}), None),                               # no code
    (_broken({("calls", (EXECUTOR, _selector("DOMAIN_SEPARATOR()"))): "0x" + "00" * 32}), None),
    (_broken({("calls", (EXECUTOR, _selector("TOKEN()"))): "0x" + encode(["address"], ["0x" + "99" * 20]).hex()}), None),
    (_broken({("calls", (TOKEN, _selector("decimals()"))): "0x" + encode(["uint8"], [18]).hex()}), None),
    (_broken({("receipts", TOKEN_TX): dict(status="0x1", contractAddress="0x" + "98" * 20,
                                              blockNumber="0x2a", blockHash="0x" + "aa" * 32)}), None),
    (_broken({("receipts", TOKEN_TX): dict(status="0x0", contractAddress=TOKEN,
                                              blockNumber="0x2a", blockHash="0x" + "aa" * 32)}), None),
    (None, FakeComet(failed={EXECUTOR_TX})),                                  # CometBFT says reverted
    (None, FakeComet(block_hashes={42: "CC" * 32, 43: "BB" * 32})),           # block hash disagreement
])
def test_any_mismatch_fails_closed(evm, comet):
    with pytest.raises(ValueError):
        _verify(evm=evm, comet=comet)
