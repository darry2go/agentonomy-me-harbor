"""The public external-wallet composition on ME testnet (chain 400); no network access."""
from __future__ import annotations

import copy
import os
from pathlib import Path
import subprocess
import sys

from eth_abi import encode
from eth_utils import keccak
import pytest

from examples.monad_commerce import public_canary
from examples.monad_commerce.public_core import ExternalWalletCore
from examples.monad_commerce.public_worker import PUBLIC_MODES, validate_bootstrap
from scripts.monad import preflight

EVM = "http://118.175.0.249:8545"
COMET = "https://beta-hub-26657.explorer-testnet.me"
TOKEN = "0x" + "11" * 20
EXECUTOR = "0x" + "22" * 20
PAYEE = "0x" + "33" * 20
OWNER = "0x" + "44" * 20
EXECUTION = "0x" + "55" * 20
RELAYER = "0x" + "66" * 20


def _deployment(**changes):
    return {"mode": "me_testnet", "chain_id": 400, "rpc_urls": [EVM, COMET], "token": TOKEN,
            "executor": EXECUTOR, "payee": PAYEE, "owner": OWNER, "execution_signer": EXECUTION,
            "relayer": RELAYER} | changes


def _signer_configuration():
    return {
        "profile": "temporary-runtime", "region": "ap-southeast-1", "account_id": "123456789012",
        "expected_role_arn": "arn:aws:iam::123456789012:role/agentonomy-dev-kms-runtime",
        "credential_directory": "/tmp/clink-kms-runtime",
        "execution_key_arn": "arn:aws:kms:ap-southeast-1:123456789012:key/11111111-1111-4111-8111-111111111111",
        "gas_key_arn": "arn:aws:kms:ap-southeast-1:123456789012:key/22222222-2222-4222-8222-222222222222",
        "scope": {
            "network": {"mode": "me_testnet", "chain_id": 400, "rpc_urls": [EVM, COMET],
                        "token": TOKEN, "executor": EXECUTOR, "payee": PAYEE},
            "owner": OWNER, "execution_address": EXECUTION, "relayer_address": RELAYER,
            "nonce_min": 0, "nonce_max": 5,
        },
    }


def _bootstrap():
    deployment = _deployment()
    return {"deployment": deployment, "signer_configuration": _signer_configuration()}


# --- Core and its signing worker accept a pinned ME deployment --------------------

def test_public_core_accepts_a_pinned_me_deployment():
    parsed = ExternalWalletCore._parse_bootstrap(_deployment(), allow_local=False)
    network = parsed[0] if isinstance(parsed, tuple) else parsed["network"]
    assert (network.mode, network.chain_id, network.network) == ("me_testnet", 400, "eip155:400")


def test_public_core_still_rejects_an_me_mode_on_another_chain():
    with pytest.raises(ValueError):
        ExternalWalletCore._parse_bootstrap(_deployment(chain_id=10143), allow_local=False)


def test_signing_worker_bootstrap_pins_the_same_me_deployment():
    with pytest.raises(ValueError):  # hosted and ERC-8004 callers stay Monad-only
        validate_bootstrap(_bootstrap())
    scope = validate_bootstrap(_bootstrap(), modes=PUBLIC_MODES)
    assert (scope.network.mode, scope.relayer_address) == ("me_testnet", RELAYER)
    drifted = _bootstrap()
    drifted["deployment"]["payee"] = "0x" + "77" * 20
    with pytest.raises(ValueError):
        validate_bootstrap(drifted, modes=PUBLIC_MODES)


# --- The operator canary prices wallet transactions from the EVM endpoint only -----

class _GasRpc:
    urls: list = []

    def __init__(self, url):
        self.url = url
        self.urls.append(url)

    def check_chain(self, chain_id):
        assert chain_id == 400

    def call(self, method, params):
        assert method == "eth_gasPrice"
        return hex(15)


def test_me_wallet_transaction_is_priced_only_by_the_evm_endpoint(tmp_path, monkeypatch):
    _GasRpc.urls = []
    monkeypatch.setattr(public_canary, "RpcClient", _GasRpc)
    canary = public_canary.PublicCanary(tmp_path, _bootstrap())
    tx = canary._wallet_transaction(TOKEN, "0x")
    assert (tx["chainId"], tx["gasPrice"]) == (hex(400), hex(15))
    assert _GasRpc.urls == [EVM]


# --- Preflight: EVM code checks plus an independent CometBFT block-hash check -------

CODE = "0x6000"
CODE_HASH = "0x" + keccak(bytes.fromhex(CODE[2:])).hex()


def _answers():
    return {keccak(text=s)[:4].hex(): encode([t], [v]).hex() for s, t, v in [
        ("decimals()", "uint8", 6), ("symbol()", "string", "TestUSD"),
        ("TOKEN()", "address", TOKEN), ("EXECUTION_CHAIN_ID()", "uint256", 400)]}


class _EvmRpc:
    urls: list = []

    def __init__(self, url):
        self.urls.append(url)

    def check_chain(self, chain_id):
        assert chain_id == 400

    def call(self, method, params):
        if method == "eth_getBlockByNumber":
            if params[0] == "finalized":
                return {"number": hex(120)}
            return {"number": params[0], "hash": "0x" + "aa" * 32}
        if method == "eth_getCode":
            return CODE
        if method == "eth_call":
            return "0x" + _answers()[params[0]["data"][2:]]
        raise AssertionError(method)


class _Comet:
    def __init__(self, url, *, latest=100, block_hash="AA" * 32, canonical=True):
        assert url == COMET
        self.latest, self.block_hash, self.canonical = latest, block_hash, canonical

    def get(self, path, params):
        if path == "status":
            return {"sync_info": {"latest_block_height": str(self.latest)}}
        if path == "block":
            return {"block_id": {"hash": self.block_hash}, "block": {"header": {"height": params["height"]}}}
        if path == "commit":
            return {"canonical": self.canonical}
        raise AssertionError(path)


def _preflight(monkeypatch, **comet):
    _EvmRpc.urls = []
    monkeypatch.setattr(preflight, "RpcClient", _EvmRpc)
    monkeypatch.setattr(preflight, "CometRpcClient", lambda url: _Comet(url, **comet))
    config = _deployment(token_code_hash=CODE_HASH, executor_code_hash=CODE_HASH)
    return preflight.inspect_configuration(config, rpc_check=True)


def test_me_preflight_cross_checks_the_boundary_block_on_cometbft(monkeypatch):
    report = _preflight(monkeypatch)
    assert report["status"] == "deployed_configuration_verified"
    assert report["finality_rule"] == "cometbft_commit"
    assert report["artifact_directory"] == "contracts/out-me"
    assert _EvmRpc.urls == [EVM]
    # The boundary is the lower of EVM finalized and CometBFT latest.
    assert [o["source"] for o in report["observations"]] == ["evm", "cometbft"]
    assert {o["canonical_boundary"]["number"] for o in report["observations"]} == {100}


@pytest.mark.parametrize("comet", [{"block_hash": "BB" * 32}, {"canonical": False}])
def test_me_preflight_fails_closed_when_cometbft_disagrees(monkeypatch, comet):
    with pytest.raises(ValueError, match="CometBFT"):
        _preflight(monkeypatch, **comet)


def test_monad_preflight_still_reads_the_default_artifacts():
    report = preflight.inspect_configuration({"mode": "monad_testnet", "chain_id": 10143})
    assert report["artifact_directory"] == "contracts/out"


# --- Catalog and delivery labels report the real settlement network ---------------

def test_public_catalog_labels_the_me_settlement_mode(tmp_path):
    # Marketplace and Core both ship a ``services`` package; import like the worker does.
    script = """
from types import SimpleNamespace
from examples.monad_commerce import public_runtime
provider, offering = SimpleNamespace(metadata={}), SimpleNamespace(metadata={})
public_runtime.BudgetCommerceRuntime._register_catalog = lambda self: (provider, (offering,))
runtime = object.__new__(public_runtime.PublicCommerceRuntime)
runtime._network = "eip155:400"
runtime.repository = SimpleNamespace(upsert_provider=lambda p: None, upsert_offering=lambda o: None)
runtime._register_catalog()
assert provider.metadata["settlement_mode"] == offering.metadata["settlement_mode"] == "me_testnet"
runtime._network = "eip155:1"
try:
    runtime._register_catalog()
except ValueError:
    print("ok")
"""
    root = Path(__file__).resolve().parents[2]
    env = {name: os.environ[name] for name in ("PATH", "LANG", "TMPDIR") if name in os.environ}
    env["PYTHONPATH"] = os.pathsep.join(str(root / path) for path in (
        "apps/marketplace", "apps/facilitator", "apps/core", "apps/node", "."))
    result = subprocess.run([sys.executable, "-c", script], cwd=root, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0 and result.stdout.strip() == "ok", result.stderr
