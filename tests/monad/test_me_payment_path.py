"""The relayer payment path on ME testnet (chain 400) without contacting a network."""
from __future__ import annotations

import copy
import io
import json

import pytest

from agentonomy_commerce import budget_backend, signer_process
from agentonomy_commerce.budget_backend import BudgetBackend
from agentonomy_commerce.budget_network import NetworkConfig
from agentonomy_commerce.relayer_gate import RelayerGate, RelayerGateError

EVM = "http://118.175.0.249:8545"
COMET = "https://beta-hub-26657.explorer-testnet.me"
TOKEN = "0x" + "11" * 20
EXECUTOR = "0x" + "22" * 20
PAYEE = "0x" + "33" * 20
OWNER = "0x" + "44" * 20
RELAYER = "0x" + "66" * 20


def _me_network():
    return NetworkConfig("me_testnet", 400, (EVM, COMET), TOKEN, EXECUTOR, PAYEE)


def _monad_network():
    return NetworkConfig("monad_testnet", 10143, ("https://rpc1.example", "https://rpc2.example"),
                         TOKEN, EXECUTOR, PAYEE)


# --- BudgetBackend: EVM JSON-RPC must never be sent to the CometBFT URL ---------

class _RecordingRpc:
    calls: list = []

    def __init__(self, url, *, writable=False):
        self.url, self.writable = url, writable

    def check_chain(self, chain_id):
        self.calls.append((self.url, "eth_chainId"))
        if chain_id != 400:
            raise AssertionError(chain_id)

    def call(self, method, params):
        self.calls.append((self.url, method))
        return {"eth_call": "0x" + "00" * 31 + "7b", "eth_getTransactionCount": "0x5"}[method]


def _backend(monkeypatch):
    _RecordingRpc.calls = []
    monkeypatch.setattr(budget_backend, "RpcClient", _RecordingRpc)
    return BudgetBackend(_me_network(), relayer_address=RELAYER, execution_signer_address=OWNER,
                         execution_sign=lambda digest: b"", transaction_sign=lambda tx: b"")


def test_me_backend_reads_and_writes_only_the_evm_endpoint(monkeypatch):
    backend = _backend(monkeypatch)
    assert [(client.url, client.writable) for client in backend.clients] == [(EVM, True)]
    assert backend.allowance(OWNER) == 123
    assert backend.pending_nonce() == 5
    assert _RecordingRpc.calls and all(url == EVM for url, _ in _RecordingRpc.calls)


# --- RelayerGate: the proof chain must be the gate's own chain ----------------------

def _proof(chain_id):
    return {
        "tenant_id": "tenant-1", "purchase_id": "purchase-1", "owner": OWNER,
        "verified": True, "two_rpc_verified": True, "chain_id": chain_id, "receipt_status": 1,
        "transaction_hash": "0x" + "ab" * 32, "token": TOKEN, "payee": PAYEE, "amount_atomic": "300000",
    }


def test_me_gate_completes_only_with_a_chain_400_proof(tmp_path):
    gate = RelayerGate(tmp_path / "gate", _me_network(), RELAYER)
    with gate.enter("tenant-1", "purchase-1", OWNER) as lease:
        with pytest.raises(RelayerGateError, match="chain_id"):
            lease.complete_verified_payment(_proof(10143))
        assert lease.complete_verified_payment(_proof(400))["transaction_hash"] == "0x" + "ab" * 32


def test_monad_gate_still_rejects_an_me_proof(tmp_path):
    gate = RelayerGate(tmp_path / "gate", _monad_network(), RELAYER)
    with gate.enter("tenant-1", "purchase-1", OWNER) as lease:
        with pytest.raises(RelayerGateError, match="chain_id"):
            lease.complete_verified_payment(_proof(400))


def test_gate_still_refuses_local_anvil(tmp_path):
    local = NetworkConfig("local_anvil", 31337, ("http://127.0.0.1:8545",) * 2, TOKEN, EXECUTOR, PAYEE)
    with pytest.raises(RelayerGateError):
        RelayerGate(tmp_path / "gate", local, RELAYER)


# --- KMS signer: ME is an explicit opt-in, never the default ------------------------

def _signer_config():
    return {
        "profile": "temporary-runtime", "region": "ap-southeast-1", "account_id": "123456789012",
        "expected_role_arn": "arn:aws:iam::123456789012:role/agentonomy-dev-kms-runtime",
        "credential_directory": "/tmp/clink-kms-runtime",
        "execution_key_arn": "arn:aws:kms:ap-southeast-1:123456789012:key/11111111-1111-4111-8111-111111111111",
        "gas_key_arn": "arn:aws:kms:ap-southeast-1:123456789012:key/22222222-2222-4222-8222-222222222222",
        "scope": {
            "network": {"mode": "me_testnet", "chain_id": 400, "rpc_urls": [EVM, COMET],
                        "token": TOKEN, "executor": EXECUTOR, "payee": PAYEE},
            "owner": OWNER, "execution_address": "0x" + "55" * 20,
            "relayer_address": RELAYER, "nonce_min": 0, "nonce_max": 5,
        },
    }


def test_signer_configuration_is_monad_only_unless_me_is_requested():
    with pytest.raises(ValueError):
        signer_process.validate_configuration(_signer_config())
    scope = signer_process.validate_configuration(_signer_config(), modes=("me_testnet",))
    assert (scope.network.mode, scope.network.chain_id) == ("me_testnet", 400)
    with pytest.raises(ValueError):  # an ME opt-in never admits a Monad scope
        monad = copy.deepcopy(_signer_config())
        monad["scope"]["network"].update(mode="monad_testnet", chain_id=10143,
                                         rpc_urls=["https://rpc1.example", "https://rpc2.example"])
        signer_process.validate_configuration(monad, modes=("me_testnet",))


@pytest.mark.parametrize("modes", [("local_anvil",), ("me_testnet", "local_anvil"), ()])
def test_signer_never_admits_local_or_empty_modes(modes):
    with pytest.raises(ValueError):
        signer_process.validate_configuration(_signer_config(), modes=modes)


def test_signer_worker_serves_an_me_scope_and_reports_its_real_mode(monkeypatch, capsys):
    monkeypatch.setattr(signer_process, "_load_signer", lambda configuration, scope: object())
    requests = [_signer_config(), {"id": 1, "method": "health", "params": {}}]
    monkeypatch.setattr("sys.stdin", io.StringIO("".join(json.dumps(r) + "\n" for r in requests)))
    assert signer_process.worker_main() == 0
    response = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert response == {"id": 1, "ok": True,
                        "result": {"status": "ready", "mode": "me_testnet", "credentials_exposed": False}}
