"""ME testnet observations: one EVM JSON-RPC cross-checked by an independent CometBFT node.

ME Network runs Ethermint on CometBFT. Its only public EVM JSON-RPC is plain
HTTP, so a payment is never trusted from it alone. The second observation is
rebuilt from an independently operated HTTPS CometBFT node: the transaction
bytes (target and calldata), the ``tx_log`` events (logs), the execution
result and the committed block hash. Ethermint's EVM block hash equals the
CometBFT block hash, so both observations name the same block.

Both observations use the JSON-RPC shape that ``budget_watcher`` already
verifies field by field and then requires to agree. Nothing here decides that a
payment happened; it only gathers evidence. ``None`` means "not provable yet"
and must keep the purchase pending.
"""
from __future__ import annotations

import base64
import json
import re
import struct
import time

import httpx

from agentonomy_commerce.budget_network import RpcClient, quantity

FINALITY_KIND = "me_cometbft"
_MSG_ETHEREUM_TX = "/ethermint.evm.v1.MsgEthereumTx"
# Field numbers of (chain_id, nonce, to, value, data) in each Ethermint tx data type.
_TX_DATA_FIELDS = {
    "/ethermint.evm.v1.DynamicFeeTx": (1, 2, 6, 7, 8),
    "/ethermint.evm.v1.AccessListTx": (1, 2, 5, 6, 7),
    "/ethermint.evm.v1.LegacyTx": (None, 1, 4, 5, 6),
}
_HASH = re.compile(r"^0x[0-9a-f]{64}$")
_COMET_HASH = re.compile(r"^[0-9A-Fa-f]{64}$")
_MAX_RESPONSE = 2_000_000


class CometRpcClient:
    """Read-only CometBFT RPC over HTTPS (URL already validated by NetworkConfig)."""

    _PATHS = frozenset({"status", "block", "commit", "tx_search"})

    def __init__(self, url: str):
        self.url = url

    def get(self, path: str, params: dict):
        if path not in self._PATHS:
            raise ValueError("CometBFT method is outside this client's scope")
        for attempt in range(3):
            try:
                with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
                    response = client.get(f"{self.url}/{path}", params=params)
                    response.raise_for_status()
                    if len(response.content) > _MAX_RESPONSE:
                        raise RuntimeError("CometBFT response too large; status may be unknown")
                    data = response.json()
                if not isinstance(data, dict) or "error" in data or not isinstance(data.get("result"), dict):
                    raise ValueError("invalid CometBFT response")
                return data["result"]
            except RuntimeError:
                raise
            except (httpx.HTTPError, ValueError):
                if attempt < 2:
                    time.sleep((0.1, 0.2)[attempt])
                    continue
                raise RuntimeError("CometBFT request failed; status may be unknown") from None


# --- protobuf (only the fields needed) ------------------------------------------------

def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        if pos >= len(data) or shift > 63:
            raise ValueError("truncated protobuf varint")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def _fields(data: bytes) -> list[tuple[int, object]]:
    out, pos = [], 0
    while pos < len(data):
        key, pos = _read_varint(data, pos)
        number, wire = key >> 3, key & 7
        if number == 0:
            raise ValueError("invalid protobuf field")
        if wire == 0:
            value, pos = _read_varint(data, pos)
        elif wire == 1:
            if pos + 8 > len(data):
                raise ValueError("truncated protobuf fixed64")
            value, pos = data[pos:pos + 8], pos + 8
        elif wire == 2:
            size, pos = _read_varint(data, pos)
            if pos + size > len(data):
                raise ValueError("truncated protobuf bytes")
            value, pos = data[pos:pos + size], pos + size
        elif wire == 5:
            if pos + 4 > len(data):
                raise ValueError("truncated protobuf fixed32")
            value, pos = data[pos:pos + 4], pos + 4
        else:
            raise ValueError("unsupported protobuf wire type")
        out.append((number, value))
    return out


def _one(fields, number: int, *, required: bool = True):
    values = [value for field, value in fields if field == number]
    if len(values) > 1:
        raise ValueError("repeated protobuf field where one is expected")
    if not values:
        if required:
            raise ValueError("missing protobuf field")
        return None
    if not isinstance(values[0], bytes):
        raise ValueError("unexpected protobuf wire type")
    return values[0]


def _one_varint(fields, number: int) -> int:
    values = [value for field, value in fields if field == number]
    if len(values) > 1 or (values and not isinstance(values[0], int)):
        raise ValueError("invalid protobuf varint field")
    return values[0] if values else 0


def _unpack_any(raw: bytes) -> tuple[str, bytes]:
    fields = _fields(raw)
    return _one(fields, 1).decode("ascii"), _one(fields, 2, required=False) or b""


def decode_ethereum_tx(raw: bytes) -> dict:
    """Decode a CometBFT TxRaw holding exactly one MsgEthereumTx."""
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise ValueError("empty transaction bytes")
    try:
        body = _fields(_one(_fields(bytes(raw)), 1))
        messages = [value for field, value in body if field == 1]
        if len(messages) != 1 or not isinstance(messages[0], bytes):
            raise ValueError("expected exactly one message")
        type_url, msg = _unpack_any(messages[0])
        if type_url != _MSG_ETHEREUM_TX:
            raise ValueError("message is not MsgEthereumTx")
        msg_fields = _fields(msg)
        data_type, tx_data = _unpack_any(_one(msg_fields, 1))
        if data_type not in _TX_DATA_FIELDS:
            raise ValueError("unsupported Ethereum tx data type")
        chain_field, nonce_field, to_field, value_field, input_field = _TX_DATA_FIELDS[data_type]
        tx_fields = _fields(tx_data)
        chain_raw = _one(tx_fields, chain_field) if chain_field else None
        nonce = _one_varint(tx_fields, nonce_field)
        value_raw = _one(tx_fields, value_field, required=False)
        value = int(value_raw.decode("ascii")) if value_raw else 0
        if value < 0:
            raise ValueError("negative transaction value")
        to = _one(tx_fields, to_field, required=False)
        tx_input = _one(tx_fields, input_field, required=False) or b""
        tx_hash = _one(msg_fields, 3).decode("ascii").lower()
        chain_id = int(chain_raw.decode("ascii")) if chain_raw else None
        to_address = to.decode("ascii").lower() if to else None
    except (UnicodeDecodeError, ValueError) as error:
        raise ValueError(f"invalid MsgEthereumTx bytes: {error}") from None
    if not _HASH.fullmatch(tx_hash):
        raise ValueError("invalid MsgEthereumTx hash")
    if to_address is None or not re.fullmatch(r"0x[0-9a-f]{40}", to_address):
        raise ValueError("MsgEthereumTx must call a contract")
    return {"hash": tx_hash, "to": to_address, "chain_id": chain_id, "input": tx_input,
            "nonce": nonce, "value": value}


# --- observation builders ---------------------------------------------------------------

def _comet_hash(value) -> str:
    if not isinstance(value, str) or not _COMET_HASH.fullmatch(value):
        raise ValueError("invalid CometBFT block hash")
    return "0x" + value.lower()


def _block_hash(comet, height: int) -> str:
    block = comet.get("block", {"height": str(height)})
    header_height = int(block["block"]["header"]["height"])
    if header_height != height:
        raise ValueError("CometBFT returned the wrong block")
    return _comet_hash(block["block_id"]["hash"])


def _attributes(events, kind: str) -> list[list[dict]]:
    return [event.get("attributes", []) for event in events if event.get("type") == kind]


def _comet_observation(config, tx_hash: str, comet, common: int):
    # CometBFT URI parameters take string arguments wrapped in double quotes.
    found = comet.get("tx_search", {"query": f"\"ethereum_tx.ethereumTxHash='{tx_hash}'\""})
    txs = found.get("txs")
    if not isinstance(txs, list):
        raise ValueError("invalid CometBFT tx_search result")
    if not txs:
        return None
    if len(txs) != 1:
        raise ValueError("CometBFT returned more than one transaction for the hash")
    entry = txs[0]
    height = int(entry["height"])
    if height > common:
        return None
    commit = comet.get("commit", {"height": str(height)})
    if commit.get("canonical") is not True:
        return None
    block_hash = _block_hash(comet, height)
    if _comet_hash(commit["signed_header"]["commit"]["block_id"]["hash"]) != block_hash:
        raise ValueError("CometBFT commit does not match block")
    decoded = decode_ethereum_tx(base64.b64decode(entry["tx"], validate=True))
    if decoded["hash"] != tx_hash:
        raise ValueError("MsgEthereumTx hash does not match the searched transaction")
    if decoded["chain_id"] is not None and decoded["chain_id"] != config.chain_id:
        raise ValueError("MsgEthereumTx chain ID does not match network")

    result = entry["tx_result"]
    events = result.get("events", [])
    ethereum_tx = [attr for attrs in _attributes(events, "ethereum_tx") for attr in attrs]
    if not any(attr.get("key") == "ethereumTxHash" and str(attr.get("value", "")).lower() == tx_hash
               for attr in ethereum_tx):
        raise ValueError("CometBFT events do not name the transaction")
    # The node recovers the EVM signer and reports it on the evm module's message event.
    senders = []
    for attrs in _attributes(events, "message"):
        values = {attr.get("key"): attr.get("value") for attr in attrs}
        if values.get("module") == "evm":
            senders.append(str(values.get("sender", "")).lower())
    if len(senders) != 1 or not re.fullmatch(r"0x[0-9a-f]{40}", senders[0]):
        raise ValueError("CometBFT events must name exactly one EVM signer")
    sender = senders[0]
    # Ethermint keeps code 0 for an EVM revert and only marks it ethereumTxFailed.
    succeeded = result.get("code") == 0 and not any(attr.get("key") == "ethereumTxFailed"
                                                    for attr in ethereum_tx)
    logs = []
    for attrs in _attributes(events, "tx_log"):
        for attr in attrs:
            if attr.get("key") != "txLog":
                continue
            log = json.loads(attr["value"])
            if (log.get("blockNumber") != height
                    or str(log.get("transactionHash", "")).lower() != tx_hash
                    or str(log.get("blockHash", "")).lower() != block_hash):
                raise ValueError("CometBFT log does not match its transaction block")
            logs.append({"address": str(log["address"]).lower(), "topics": list(log["topics"]),
                         "data": "0x" + base64.b64decode(log.get("data") or "", validate=True).hex(),
                         "transactionHash": tx_hash, "blockHash": block_hash, "blockNumber": hex(height),
                         "logIndex": hex(int(log["logIndex"])), "removed": bool(log.get("removed"))})
    block_ref = {"number": hex(height), "hash": block_hash}
    return {
        "source": "cometbft",
        "chain_id": hex(config.chain_id),
        "transaction": {"hash": tx_hash, "from": sender, "to": decoded["to"],
                        "input": "0x" + decoded["input"].hex(), "value": hex(decoded["value"]),
                        "nonce": hex(decoded["nonce"]), "blockNumber": hex(height), "blockHash": block_hash,
                        **({"chainId": hex(decoded["chain_id"])} if decoded["chain_id"] is not None else {})},
        "receipt": {"transactionHash": tx_hash, "status": "0x1" if succeeded else "0x0",
                    "blockNumber": hex(height), "blockHash": block_hash, "from": sender,
                    "to": decoded["to"], "logs": logs},
        "canonical_block": block_ref,
        "finality": {"kind": FINALITY_KIND, "verified": True,
                     "canonical_block": {"number": hex(common), "hash": _block_hash(comet, common)}},
    }


def _evm_observation(config, tx_hash: str, evm, common: int):
    receipt = evm.call("eth_getTransactionReceipt", [tx_hash])
    if receipt is None:
        return None
    height = quantity(receipt["blockNumber"])
    if height > common:
        return None
    boundary = evm.call("eth_getBlockByNumber", [hex(common), False])
    canonical = evm.call("eth_getBlockByNumber", [hex(height), False])
    transaction = evm.call("eth_getTransactionByHash", [tx_hash])
    if not all((boundary, canonical, transaction)):
        return None
    if quantity(boundary["number"]) != common or quantity(canonical["number"]) != height:
        raise ValueError("RPC returned the wrong canonical block")
    return {"source": "evm_rpc", "chain_id": hex(config.chain_id), "transaction": transaction,
            "receipt": receipt, "canonical_block": canonical,
            "finality": {"kind": FINALITY_KIND, "verified": True, "canonical_block": boundary}}


def fetch_me_observations(config, tx_hash: str, *, evm=None, comet=None):
    """Return ``[evm_observation, cometbft_observation]`` or ``None`` while unprovable."""
    if config.mode != "me_testnet":
        raise ValueError("ME observations require me_testnet")
    tx_hash = tx_hash.lower()
    if not _HASH.fullmatch(tx_hash):
        raise ValueError("transaction hash required")
    evm = evm or RpcClient(config.evm_rpc_url)
    comet = comet or CometRpcClient(config.cometbft_rpc_url)
    evm.check_chain(config.chain_id)
    evm_final = quantity(evm.call("eth_getBlockByNumber", ["finalized", False])["number"])
    comet_latest = int(comet.get("status", {})["sync_info"]["latest_block_height"])
    # Both sources must prove the SAME boundary; one may be ahead of the other.
    common = min(evm_final, comet_latest)
    first = _evm_observation(config, tx_hash, evm, common)
    if first is None:
        return None
    second = _comet_observation(config, tx_hash, comet, common)
    if second is None:
        return None
    return [first, second]
