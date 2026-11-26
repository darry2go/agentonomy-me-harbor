"""Independently verify an ME testnet TestUSD + budget executor deployment; never signs or broadcasts.

Reads contract state over the EVM JSON-RPC and cross-checks both deployment
transactions against an independent HTTPS CometBFT node (execution result,
committed block hash and canonical commit). Prints JSON evidence for
docs/metaearth/acceptance.md. Exit code 0 only for ``status == "verified"``.
"""
from __future__ import annotations

import argparse
import json
import sys

from eth_abi import decode, encode
from eth_utils import keccak

from agentonomy_commerce.budget_network import NetworkConfig, RpcClient, address, quantity
from agentonomy_commerce.me_observations import CometRpcClient

ME_CHAIN_ID = 400
_DOMAIN_TYPEHASH = keccak(text="EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)")


def domain_separator(chain_id: int, executor: str) -> bytes:
    return keccak(encode(["bytes32", "bytes32", "bytes32", "uint256", "address"], [
        _DOMAIN_TYPEHASH, keccak(text="Agentonomy Budget Executor"), keccak(text="1"), chain_id, executor]))


def pre_shanghai_only(code_hex: str) -> bool:
    """Same rule as DeployAgentonomyMeTestnet._preShanghaiOnly, applied to deployed runtime code."""
    code = bytes.fromhex(code_hex[2:]) if isinstance(code_hex, str) and code_hex.startswith("0x") else b""
    if len(code) < 2:
        return False
    metadata = int.from_bytes(code[-2:], "big")
    if metadata + 2 > len(code):
        return False
    index, end = 0, len(code) - metadata - 2
    while index < end:
        op = code[index]
        if 0x5C <= op <= 0x5F:
            return False
        index += 1 + (op - 0x5F if 0x60 <= op <= 0x7F else 0)
    return True


def _call(evm, to: str, signature: str, args_types=(), args=(), returns=("uint256",)):
    data = "0x" + keccak(text=signature)[:4].hex() + encode(list(args_types), list(args)).hex()
    raw = evm.call("eth_call", [{"to": to, "data": data}, "latest"])
    return decode(list(returns), bytes.fromhex(raw[2:]))[0]


def _deployment_tx(evm, comet, tx_hash: str, contract: str):
    receipt = evm.call("eth_getTransactionReceipt", [tx_hash])
    if receipt is None:
        return None
    if quantity(receipt["status"]) != 1:
        raise ValueError(f"deployment {tx_hash} did not succeed")
    created = receipt.get("contractAddress")
    if not created or address(created) != contract:
        raise ValueError(f"deployment {tx_hash} created a different contract")
    height, block_hash = quantity(receipt["blockNumber"]), receipt["blockHash"].lower()
    found = comet.get("tx_search", {"query": f"\"ethereum_tx.ethereumTxHash='{tx_hash}'\""}).get("txs", [])
    if not found:
        return None
    if len(found) != 1 or int(found[0]["height"]) != height:
        raise ValueError(f"CometBFT does not place {tx_hash} in the receipt block")
    result = found[0]["tx_result"]
    attrs = [a for e in result.get("events", []) if e.get("type") == "ethereum_tx" for a in e.get("attributes", [])]
    if result.get("code") != 0 or any(a.get("key") == "ethereumTxFailed" for a in attrs):
        raise ValueError(f"CometBFT reports deployment {tx_hash} as failed")
    if not comet.get("commit", {"height": str(height)}).get("canonical"):
        return None
    block = comet.get("block", {"height": str(height)})
    if int(block["block"]["header"]["height"]) != height or "0x" + block["block_id"]["hash"].lower() != block_hash:
        raise ValueError(f"CometBFT block hash disagrees for {tx_hash}")
    return {"transaction_hash": tx_hash, "contract": contract, "block_number": height, "block_hash": block_hash}


def verify_deployment(*, evm_rpc_url, cometbft_rpc_url, token, executor, owner, supply,
                      token_tx, executor_tx, evm=None, comet=None):
    token, executor, owner = address(token), address(executor), address(owner)
    if type(supply) is not int or supply <= 0:
        raise ValueError("supply must be a positive atomic integer")
    # Reuse the ME network rules (HTTP EVM allowed, HTTPS CometBFT on another host).
    # payee is not used by this check; owner stands in to satisfy the shape.
    config = NetworkConfig("me_testnet", ME_CHAIN_ID, (evm_rpc_url, cometbft_rpc_url), token, executor, owner)
    evm = evm or RpcClient(config.evm_rpc_url)
    comet = comet or CometRpcClient(config.cometbft_rpc_url)
    evm.check_chain(ME_CHAIN_ID)

    transactions = []
    for tx_hash, contract in ((token_tx.lower(), token), (executor_tx.lower(), executor)):
        observed = _deployment_tx(evm, comet, tx_hash, contract)
        if observed is None:
            return {"status": "pending", "verified": False, "broadcast": False}
        transactions.append(observed)

    for contract in (token, executor):
        if not pre_shanghai_only(evm.call("eth_getCode", [contract, "latest"])):
            raise ValueError(f"{contract} has no code or uses opcodes ME's EVM cannot run")

    symbol = _call(evm, token, "symbol()", returns=("string",))
    decimals = _call(evm, token, "decimals()", returns=("uint8",))
    total = _call(evm, token, "totalSupply()")
    balance = _call(evm, token, "balanceOf(address)", ("address",), (owner,))
    if (symbol, decimals, total, balance) != ("TestUSD", 6, supply, supply):
        raise ValueError("token is not the expected six-decimal TestUSD with the owner holding the supply")

    bound_token = address(_call(evm, executor, "TOKEN()", returns=("address",)))
    chain_id = _call(evm, executor, "EXECUTION_CHAIN_ID()")
    separator = _call(evm, executor, "DOMAIN_SEPARATOR()", returns=("bytes32",))
    if bound_token != token or chain_id != ME_CHAIN_ID or separator != domain_separator(ME_CHAIN_ID, executor):
        raise ValueError("executor is not bound to this token, chain 400 and its own address")

    return {
        "status": "verified", "verified": True, "broadcast": False, "chain_id": ME_CHAIN_ID,
        "token": {"address": token, "symbol": symbol, "decimals": decimals,
                  "total_supply_atomic": str(total), "owner_balance_atomic": str(balance)},
        "executor": {"address": executor, "token": bound_token, "execution_chain_id": chain_id,
                     "domain_separator_matches": True},
        "deployment_transactions": transactions,
        "real_funds": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evm-rpc", required=True)
    parser.add_argument("--cometbft-rpc", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--executor", required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--supply", required=True, type=int, help="TestUSD supply in atomic units (6 decimals)")
    parser.add_argument("--token-tx", required=True)
    parser.add_argument("--executor-tx", required=True)
    args = parser.parse_args()
    try:
        result = verify_deployment(evm_rpc_url=args.evm_rpc, cometbft_rpc_url=args.cometbft_rpc,
            token=args.token, executor=args.executor, owner=args.owner, supply=args.supply,
            token_tx=args.token_tx, executor_tx=args.executor_tx)
    except (ValueError, RuntimeError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "failed", "verified": False, "broadcast": False, "error": str(exc)}))
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "verified" else 2


if __name__ == "__main__":
    sys.exit(main())
