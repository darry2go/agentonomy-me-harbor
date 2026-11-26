"""ME testnet: EVM JSON-RPC observation cross-checked by an independent CometBFT node."""
from __future__ import annotations

import base64
import json
from copy import deepcopy
from pathlib import Path

import pytest
from eth_abi import encode
from eth_utils import keccak

from agentonomy_commerce import me_observations
from agentonomy_commerce.budget_network import NetworkConfig
from agentonomy_commerce.me_observations import decode_ethereum_tx, fetch_me_observations
from budget_watcher import (
    BudgetWatcherError,
    ExpectedPayment,
    RpcDisagreement,
    verify_payment,
    verify_reverted_payment,
)

FIXTURE = Path(__file__).parent / "fixtures" / "me_testnet_ethereum_tx.json"

CHAIN_ID = 400
TX_HASH = "0x" + "10" * 32
BLOCK_HASH = "0x" + "20" * 32
NEXT_HASH = "0x" + "21" * 32
HEIGHT = 42
EXECUTOR = "0x" + "99" * 20
TOKEN = "0x" + "44" * 20
OWNER = "0x" + "ed" * 20
PAYEE = "0x" + "22" * 20
RELAYER = "0x" + "55" * 20
GRANT_HASH = "0x" + "aa" * 32
GRANT_ID = "0x" + "bb" * 32
PURCHASE_ID = "0x" + "cc" * 32
QUOTE_HASH = "0x" + "dd" * 32
AMOUNT = 250
CALLDATA = "0xa4b6c2de" + "11" * 64

PAYMENT_TOPIC = "0x" + keccak(
    text="PaymentExecuted(bytes32,bytes32,address,bytes32,bytes32,address,address,uint256)").hex()
TRANSFER_TOPIC = "0x" + keccak(text="Transfer(address,address,uint256)").hex()


def _word(address: str) -> str:
    return "0x" + (bytes(12) + bytes.fromhex(address[2:])).hex()


def _logs():
    payment_data = encode(["bytes32", "bytes32", "address", "address", "uint256"],
        [bytes.fromhex(GRANT_ID[2:]), bytes.fromhex(QUOTE_HASH[2:]), TOKEN, PAYEE, AMOUNT])
    return [
        dict(address=EXECUTOR, topics=[PAYMENT_TOPIC, GRANT_HASH, PURCHASE_ID, _word(OWNER)],
             data=payment_data, logIndex=0),
        dict(address=TOKEN, topics=[TRANSFER_TOPIC, _word(OWNER), _word(PAYEE)],
             data=AMOUNT.to_bytes(32, "big"), logIndex=1),
    ]


def _expected(chain_id: int = CHAIN_ID) -> ExpectedPayment:
    return ExpectedPayment(tx_hash=TX_HASH, chain_id=chain_id, executor=EXECUTOR, owner=OWNER,
        payee=PAYEE, token=TOKEN, amount=AMOUNT, grant_hash=GRANT_HASH, grant_id=GRANT_ID,
        purchase_id=PURCHASE_ID, quote_hash=QUOTE_HASH, calldata=CALLDATA)


# --- minimal protobuf encoder (test side only) -------------------------------

def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _field(number: int, payload: bytes) -> bytes:
    return _varint(number << 3 | 2) + _varint(len(payload)) + payload


def _any(type_url: str, value: bytes) -> bytes:
    return _field(1, type_url.encode()) + _field(2, value)


def _tx_bytes(*, to: str = EXECUTOR, data: str = CALLDATA, tx_hash: str = TX_HASH,
              chain_id: str = "400", messages: int = 1, nonce: int = 5, value: str = "0") -> bytes:
    inner = (_field(1, chain_id.encode()) + _varint(2 << 3) + _varint(nonce)
             + _field(6, to.encode()) + _field(7, value.encode())
             + _field(8, bytes.fromhex(data[2:])))
    msg = _field(1, _any("/ethermint.evm.v1.DynamicFeeTx", inner)) + _field(3, tx_hash.encode())
    body = b"".join(_field(1, _any("/ethermint.evm.v1.MsgEthereumTx", msg)) for _ in range(messages))
    return _field(1, body)


# --- fake transports -------------------------------------------------------------

class FakeEvm:
    def __init__(self, *, finalized=HEIGHT + 1, receipt=True, status="0x1", block_hash=BLOCK_HASH,
                 logs=None):
        self.finalized = finalized
        self.receipt = receipt
        self.status = status
        self.block_hash = block_hash
        self.logs = _logs() if logs is None else logs

    def _block(self, number):
        if number > self.finalized:
            return None
        digest = self.block_hash if number == HEIGHT else "0x" + format(number, "064x")
        return {"number": hex(number), "hash": digest}

    def check_chain(self, chain_id):
        assert chain_id == CHAIN_ID

    def call(self, method, params):
        if method == "eth_getBlockByNumber":
            tag = params[0]
            return self._block(self.finalized if tag == "finalized" else int(tag, 16))
        if method == "eth_getTransactionByHash":
            return dict(hash=TX_HASH, to=EXECUTOR, input=CALLDATA, blockNumber=hex(HEIGHT),
                        blockHash=self.block_hash, chainId=hex(CHAIN_ID), **{"from": OWNER},
                        value="0x0", nonce="0x5")
        if method == "eth_getTransactionReceipt":
            if not self.receipt:
                return None
            logs = [dict(address=log["address"], topics=log["topics"], data="0x" + log["data"].hex(),
                         transactionHash=TX_HASH, blockHash=self.block_hash, blockNumber=hex(HEIGHT),
                         logIndex=hex(log["logIndex"]), removed=False) for log in self.logs]
            return dict(transactionHash=TX_HASH, status=self.status, blockNumber=hex(HEIGHT),
                        blockHash=self.block_hash, to=EXECUTOR, logs=logs, **{"from": OWNER})
        raise AssertionError(method)


class FakeComet:
    def __init__(self, *, latest=HEIGHT + 1, found=True, code=0, failed=False, canonical=True,
                 block_hash=BLOCK_HASH, tx=None, logs=None, matches=1, log_block_hash=None,
                 senders=(OWNER,)):
        self.latest = latest
        self.found = found
        self.code = code
        self.failed = failed
        self.canonical = canonical
        self.block_hash = block_hash
        self.tx = _tx_bytes() if tx is None else tx
        self.logs = _logs() if logs is None else logs
        self.matches = matches
        self.log_block_hash = block_hash if log_block_hash is None else log_block_hash
        self.senders = senders

    def _hash(self, height):
        digest = self.block_hash if height == HEIGHT else "0x" + format(height, "064x")
        return digest[2:].upper()

    def get(self, path, params):
        if path == "status":
            return {"sync_info": {"latest_block_height": str(self.latest)}}
        if path == "block":
            height = int(params["height"])
            if height > self.latest:
                raise RuntimeError("height not available")
            return {"block_id": {"hash": self._hash(height)},
                    "block": {"header": {"height": str(height), "chain_id": "mechain_400-1"}}}
        if path == "commit":
            height = int(params["height"])
            return {"canonical": self.canonical and height < self.latest,
                    "signed_header": {"header": {"height": str(height)},
                                      "commit": {"block_id": {"hash": self._hash(height)}}}}
        if path == "tx_search":
            assert params == {"query": f"\"ethereum_tx.ethereumTxHash='{TX_HASH}'\""}
            if not self.found:
                return {"txs": [], "total_count": "0"}
            ethereum_tx = [{"key": "ethereumTxHash", "value": TX_HASH}, {"key": "txIndex", "value": "0"}]
            if self.failed:
                ethereum_tx.append({"key": "ethereumTxFailed", "value": "execution reverted"})
            tx_logs = [{"key": "txLog", "value": json.dumps(dict(
                address=log["address"], topics=log["topics"],
                data=base64.b64encode(log["data"]).decode(), blockNumber=HEIGHT,
                transactionHash=TX_HASH, transactionIndex=0, blockHash=self.log_block_hash,
                logIndex=log["logIndex"], removed=False))} for log in self.logs]
            entry = {"hash": "AB" * 32, "height": str(HEIGHT), "index": 0,
                     "tx": base64.b64encode(self.tx).decode(),
                     "tx_result": {"code": self.code, "events": [
                         {"type": "message", "attributes": [
                             {"key": "sender", "value": "me1notanevmaddress"}]},
                         *[{"type": "message", "attributes": [
                             {"key": "module", "value": "evm"},
                             {"key": "sender", "value": sender.upper().replace("0X", "0x")},
                             {"key": "txType", "value": "2"}]} for sender in self.senders],
                         {"type": "ethereum_tx", "attributes": ethereum_tx},
                         {"type": "tx_log", "attributes": tx_logs}]}}
            return {"txs": [entry] * self.matches, "total_count": str(self.matches)}
        raise AssertionError(path)


def _config():
    return NetworkConfig("me_testnet", CHAIN_ID, ("http://118.175.0.249:8545",
        "https://beta-hub-26657.explorer-testnet.me"), TOKEN, EXECUTOR, PAYEE)


def _fetch(evm=None, comet=None):
    return fetch_me_observations(_config(), TX_HASH, evm=evm or FakeEvm(), comet=comet or FakeComet())


# --- decoding a real ME testnet transaction -----------------------------------------

def test_decodes_real_me_testnet_msg_ethereum_tx():
    fixture = json.loads(FIXTURE.read_text())
    decoded = decode_ethereum_tx(base64.b64decode(fixture["tx"]))
    assert decoded["hash"] == fixture["ethereum_tx_hash"]
    assert decoded["to"] == fixture["expected"]["to"]
    assert decoded["chain_id"] == fixture["expected"]["chain_id"]
    assert "0x" + decoded["input"].hex() == fixture["expected"]["input"]


@pytest.mark.parametrize("raw", [b"", b"\xff\xff", _tx_bytes(messages=2),
                                 _field(1, _field(1, _any("/cosmos.bank.v1beta1.MsgSend", b"")))])
def test_decoder_rejects_anything_but_one_ethereum_message(raw):
    with pytest.raises(ValueError):
        decode_ethereum_tx(raw)


# --- the cross-checked observation pair ----------------------------------------------

def test_cross_checked_pair_verifies_payment():
    observations = _fetch()
    result = verify_payment(_expected(), *observations)
    assert result.verified is True
    assert (result.chain_id, result.block_number, result.block_hash) == (CHAIN_ID, HEIGHT, BLOCK_HASH)
    assert result.finality_kind == "me_cometbft"
    # The second observation comes from CometBFT, not from the EVM RPC.
    assert observations[1]["source"] == "cometbft"


@pytest.mark.parametrize("comet", [
    FakeComet(found=False),                       # not indexed yet
    FakeComet(latest=HEIGHT, canonical=False),    # no canonical commit for the block yet
])
def test_unfinished_evidence_stays_pending(comet):
    assert _fetch(comet=comet) is None


def test_missing_evm_receipt_stays_pending():
    assert _fetch(evm=FakeEvm(receipt=None)) is None


@pytest.mark.parametrize("comet", [FakeComet(failed=True), FakeComet(code=11)])
def test_cometbft_failure_is_never_a_successful_payment(comet):
    observations = _fetch(comet=comet)
    with pytest.raises(BudgetWatcherError):
        verify_payment(_expected(), *observations)


def test_reverted_payment_needs_both_sources_to_agree():
    evm = FakeEvm(status="0x0", logs=[])
    observations = _fetch(evm=evm, comet=FakeComet(failed=True, logs=[]))
    assert verify_reverted_payment(_expected(), *observations).verified is True
    # EVM says reverted but CometBFT says success: disagreement, not a reverted proof.
    observations = _fetch(evm=evm, comet=FakeComet(logs=[]))
    with pytest.raises(BudgetWatcherError):
        verify_reverted_payment(_expected(), *observations)


@pytest.mark.parametrize("comet", [
    FakeComet(block_hash="0x" + "66" * 32),
    FakeComet(tx=_tx_bytes(data="0xa4b6c2de" + "12" * 64)),
    FakeComet(tx=_tx_bytes(to="0x" + "98" * 20)),
    FakeComet(logs=[{**_logs()[0]}, {**_logs()[1], "data": (AMOUNT + 1).to_bytes(32, "big")}]),
])
def test_tampered_evm_rpc_cannot_fake_a_payment(comet):
    observations = _fetch(comet=comet)
    with pytest.raises(BudgetWatcherError):
        verify_payment(_expected(), *observations)


@pytest.mark.parametrize("comet", [
    FakeComet(matches=2),
    FakeComet(tx=_tx_bytes(tx_hash="0x" + "11" * 32)),
    FakeComet(tx=_tx_bytes(chain_id="401")),
    FakeComet(log_block_hash="0x" + "77" * 32),
])
def test_inconsistent_cometbft_evidence_fails_closed(comet):
    with pytest.raises(ValueError):
        observations = _fetch(comet=comet)
        verify_payment(_expected(), *observations)


def test_rpc_disagreement_is_reported_as_disagreement():
    with pytest.raises(RpcDisagreement):
        verify_payment(_expected(), *_fetch(comet=FakeComet(block_hash="0x" + "66" * 32)))


def test_both_sources_must_prove_the_same_final_boundary():
    # EVM finalized is ahead of CometBFT; the common boundary is used on both sides.
    first, second = _fetch(evm=FakeEvm(finalized=HEIGHT + 5), comet=FakeComet(latest=HEIGHT + 2))
    assert first["finality"]["canonical_block"] == second["finality"]["canonical_block"]


def test_shared_observation_entry_point_dispatches_me_testnet(monkeypatch):
    from agentonomy_commerce import budget_observations
    calls = []
    monkeypatch.setattr(me_observations, "fetch_me_observations",
                        lambda config, tx_hash: calls.append((config.mode, tx_hash)) or "me")
    assert budget_observations.fetch_observations(_config(), TX_HASH) == "me"
    assert calls == [("me_testnet", TX_HASH)]


# --- watcher finality rules ----------------------------------------------------------------

def test_watcher_binds_me_cometbft_finality_to_chain_400():
    first, second = _fetch()
    expected_wrong_chain = deepcopy(first)
    for kind in ("monad_verified", "local"):
        bad = deepcopy(first)
        bad["finality"]["kind"] = kind
        with pytest.raises(BudgetWatcherError):
            verify_payment(_expected(), bad, second)
    for observation in (expected_wrong_chain,):
        observation["chain_id"] = 10143
        observation["transaction"]["chainId"] = hex(10143)
        with pytest.raises(BudgetWatcherError):
            verify_payment(_expected(10143), observation, observation)


# --- wallet transactions (approve / revoke) use the same ME evidence ---------------------

def test_cometbft_observation_carries_sender_value_and_nonce():
    second = _fetch()[1]
    assert second["transaction"]["from"] == OWNER
    assert second["receipt"]["from"] == OWNER
    assert (second["transaction"]["value"], second["transaction"]["nonce"]) == ("0x0", "0x5")


def _verify_wallet(monkeypatch, comet):
    from agentonomy_commerce import wallet_transactions
    pair = _fetch(comet=comet)
    monkeypatch.setattr(wallet_transactions, "fetch_observations", lambda *a: pair)
    return wallet_transactions.verify_wallet_transaction(
        _config(), owner=OWNER, tx_hash=TX_HASH, to=EXECUTOR, data=CALLDATA)


def test_wallet_transaction_verifies_with_me_cometbft_finality(monkeypatch):
    proof = _verify_wallet(monkeypatch, FakeComet())
    assert proof["finality_kind"] == "me_cometbft"
    assert (proof["owner"], proof["nonce"], proof["chain_id"]) == (OWNER, 5, CHAIN_ID)


@pytest.mark.parametrize("comet", [
    FakeComet(senders=("0x" + "56" * 20,)),
    FakeComet(tx=_tx_bytes(nonce=6)),
])
def test_wallet_transaction_rejects_sources_that_disagree(monkeypatch, comet):
    with pytest.raises(ValueError):
        _verify_wallet(monkeypatch, comet)


@pytest.mark.parametrize("comet", [FakeComet(senders=()), FakeComet(senders=(OWNER, OWNER))])
def test_cometbft_sender_must_be_one_evm_signer(comet):
    with pytest.raises(ValueError):
        _fetch(comet=comet)
