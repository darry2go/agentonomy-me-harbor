"""Read-only, fail-closed check that a seller's payee is backed by an ME ID.

ME Network's ``metaearth.kyc`` and ``metaearth.did`` modules record each ME ID
(DID) with a primary ``me1`` address, at most one ``sub_account``, a status and
a KYC level. An EVM address and its ``me1`` address share the same 20 bytes.

A payee EVM address is accepted only when all of these hold:

1. its ``me1`` address is the DID's primary address (``/metaearth/kyc/DID``)
   or, failing that, the DID's sub-account
   (``/metaearth/kyc/QuerySubAccountDidResponse``);
2. a re-read of that DID by id (``/metaearth/did/didInfo``) agrees field by
   field with the lookup;
3. the DID is ``DID_STATUS_ACTIVE`` and its KYC level reaches the configured
   minimum (``KYC_LEVEL_TWO`` by default);
4. the DID equals the expected ME ID, when one is configured.

"Not found" (HTTP 500 with gRPC code 13) on both lookups means the payee is not
bound and yields ``ME_ID_NOT_BOUND``. Any other HTTP or transport failure, or a
malformed body, yields ``ME_ID_UNAVAILABLE`` or ``ME_ID_MALFORMED``. Nothing
here ever yields a pass by default. The module holds no keys and builds no
transactions. It only gates *new* purchase admission; recovery of an
already-paid order must not depend on it.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
import time
from urllib.parse import urlencode, urlsplit
import urllib.error
import urllib.request

from eth_utils import is_address, to_checksum_address


NETWORK = "me_testnet"
DEFAULT_REST_URL = "https://beta-hub-1317.explorer-testnet.me"
MAX_RESPONSE_BYTES = 256 * 1024
ACTIVE = "DID_STATUS_ACTIVE"
KYC_LEVELS = ("KYC_LEVEL_NONE", "KYC_LEVEL_ONE", "KYC_LEVEL_TWO", "KYC_LEVEL_THREE",
              "KYC_LEVEL_FOUR", "KYC_LEVEL_FIVE")
_NOT_FOUND_CODE = 13
_DID = re.compile(r"^[1-9][0-9]{0,30}$")
_COMPARED_FIELDS = ("did", "address", "sub_account", "status", "kycLevel", "regionId")
# The public ME Hub REST node drops connections intermittently. A transient
# failure is retried a bounded number of times; "not found" and malformed
# answers are final. Exhausting the retries still refuses.
_ATTEMPTS = 3
_BACKOFF_SECONDS = (0.5, 1.0)

Transport = Callable[[str, str, "bytes | None", float], "tuple[int, bytes]"]

# --- bech32 (BIP-173) encoding of the 20-byte account address -------------------
_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_GENERATORS = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)


def _polymod(values) -> int:
    checksum = 1
    for value in values:
        top = checksum >> 25
        checksum = (checksum & 0x1FFFFFF) << 5 ^ value
        for index, generator in enumerate(_GENERATORS):
            if (top >> index) & 1:
                checksum ^= generator
    return checksum


def _bech32(hrp: str, data: bytes) -> str:
    words, accumulator, bits = [], 0, 0
    for byte in data:
        accumulator = (accumulator << 8) | byte
        bits += 8
        while bits >= 5:
            bits -= 5
            words.append((accumulator >> bits) & 31)
    if bits:
        words.append((accumulator << (5 - bits)) & 31)
    expanded = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]
    polymod = _polymod(expanded + words + [0] * 6) ^ 1
    checksum = [(polymod >> 5 * (5 - i)) & 31 for i in range(6)]
    return hrp + "1" + "".join(_CHARSET[w] for w in words + checksum)


def evm_to_me1(address: str) -> str:
    """Return the ``me1`` bech32 address for the same 20 account bytes."""
    if not isinstance(address, str) or not is_address(address):
        raise ValueError("address must be an EVM address")
    return _bech32("me", bytes.fromhex(address[2:]))


# --- configuration --------------------------------------------------------------

@dataclass(frozen=True)
class MetaEarthIdentityConfig:
    payee_evm_address: str
    min_kyc_level: str = "KYC_LEVEL_TWO"
    expected_me_id: str | None = None
    rest_url: str = DEFAULT_REST_URL
    network: str = NETWORK
    timeout: float = 10.0

    def __post_init__(self) -> None:
        if self.network != NETWORK:
            raise ValueError("network must be me_testnet")
        if not isinstance(self.payee_evm_address, str) or not is_address(self.payee_evm_address):
            raise ValueError("payee_evm_address must be an EVM address")
        object.__setattr__(self, "payee_evm_address", to_checksum_address(self.payee_evm_address))
        if self.min_kyc_level not in KYC_LEVELS[1:]:
            raise ValueError("min_kyc_level must be KYC_LEVEL_ONE or higher")
        if self.expected_me_id is not None and (
                not isinstance(self.expected_me_id, str) or not _DID.fullmatch(self.expected_me_id)):
            raise ValueError("expected_me_id must be a decimal ME ID")
        parts = urlsplit(self.rest_url) if isinstance(self.rest_url, str) else None
        if (parts is None or parts.scheme != "https" or not parts.hostname or parts.path
                or parts.query or parts.fragment or parts.username or parts.password):
            raise ValueError("rest_url must be a bare https origin")
        if (isinstance(self.timeout, bool) or not isinstance(self.timeout, (int, float))
                or not 0 < self.timeout <= 60):
            raise ValueError("timeout must be between 0 and 60 seconds")


# --- transport ------------------------------------------------------------------

def urllib_transport(method: str, url: str, body: bytes | None, timeout: float) -> tuple[int, bytes]:
    """Minimal HTTPS transport that bounds response size and never follows redirects.

    Error bodies are returned too, because ME Hub reports "not found" as HTTP 500
    with gRPC code 13 in the body."""

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):  # noqa: D401 - urllib hook
            return None

    request = urllib.request.Request(url, data=body, method=method, headers={
        "accept": "application/json", "user-agent": "agentonomy-meid-check/1"})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        try:
            return error.code, error.read(MAX_RESPONSE_BYTES + 1)
        finally:
            error.close()


# --- verifier -------------------------------------------------------------------

class _Rejected(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _NotFound(Exception):
    pass


class _Transient(Exception):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class MetaEarthIdentityVerifier:
    def __init__(self, config: MetaEarthIdentityConfig, *, transport: Transport | None = None,
                 clock: Callable[[], str] | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.config = config
        self._transport = transport or urllib_transport
        self._clock = clock or _utc_now
        self._sleep = sleep

    def verify(self) -> dict[str, object]:
        config = self.config
        me1 = evm_to_me1(config.payee_evm_address)
        result: dict[str, object] = {
            "verified": False, "reason_code": None, "network": config.network, "me_id": None,
            "me1_address": me1, "binding": None, "status": None, "kyc_level": None,
            "min_kyc_level": config.min_kyc_level, "region_id": None,
            "bound_evm_address": config.payee_evm_address, "observed_at": None,
            "source": "me_hub_rest:" + config.rest_url,
        }
        try:
            binding, info = self._lookup(me1)
            result.update(me_id=info["did"], binding=binding, status=info["status"],
                          kyc_level=info["kycLevel"], region_id=info["regionId"])
            self._check(me1, binding, info)
        except _Rejected as rejected:
            result["reason_code"] = rejected.reason
        except Exception:  # noqa: BLE001 - any unexpected failure must refuse, never pass
            result["reason_code"] = "ME_ID_UNAVAILABLE"
        else:
            result["verified"] = True
        result["observed_at"] = self._clock()
        return result

    def _lookup(self, me1: str) -> tuple[str, dict[str, str]]:
        try:
            return "primary", self._get_info("/metaearth/kyc/DID", {"address": me1})
        except _NotFound:
            pass
        try:
            return "sub_account", self._get_info("/metaearth/kyc/QuerySubAccountDidResponse", {"sub_account": me1})
        except _NotFound:
            raise _Rejected("ME_ID_NOT_BOUND") from None

    def _check(self, me1: str, binding: str, info: dict[str, str]) -> None:
        bound = info["address"] if binding == "primary" else info["sub_account"]
        if bound != me1:
            raise _Rejected("ME_ID_BINDING_MISMATCH")
        try:
            reread = self._get_info("/metaearth/did/didInfo", {"did": info["did"]})
        except _NotFound:
            raise _Rejected("ME_ID_INCONSISTENT") from None
        if any(reread[field] != info[field] for field in _COMPARED_FIELDS):
            raise _Rejected("ME_ID_INCONSISTENT")
        if self.config.expected_me_id is not None and info["did"] != self.config.expected_me_id:
            raise _Rejected("ME_ID_MISMATCH")
        if info["status"] != ACTIVE:
            raise _Rejected("ME_ID_INACTIVE")
        if KYC_LEVELS.index(info["kycLevel"]) < KYC_LEVELS.index(self.config.min_kyc_level):
            raise _Rejected("ME_ID_KYC_INSUFFICIENT")

    def _get_info(self, path: str, params: dict[str, str]) -> dict[str, str]:
        url = f"{self.config.rest_url}{path}?{urlencode(params)}"
        for attempt in range(_ATTEMPTS):
            try:
                return self._get_info_once(url)
            except _Transient:
                if attempt + 1 == _ATTEMPTS:
                    raise _Rejected("ME_ID_UNAVAILABLE") from None
                self._sleep(_BACKOFF_SECONDS[attempt])
        raise _Rejected("ME_ID_UNAVAILABLE")

    def _get_info_once(self, url: str) -> dict[str, str]:
        try:
            status, body = self._transport("GET", url, None, float(self.config.timeout))
        except Exception:  # noqa: BLE001 - transport failure is "cannot verify yet"
            raise _Transient() from None
        if not isinstance(body, (bytes, bytearray)) or len(body) > MAX_RESPONSE_BYTES:
            raise _Rejected("ME_ID_UNAVAILABLE")
        try:
            payload = json.loads(body)
        except ValueError:
            payload = None
        if status == 500 and isinstance(payload, dict) and payload.get("code") == _NOT_FOUND_CODE:
            raise _NotFound()
        if status != 200:
            raise _Transient()
        info = payload.get("info") if isinstance(payload, dict) else None
        if not isinstance(info, dict):
            raise _Rejected("ME_ID_MALFORMED")
        return self._validated_info(info)

    @staticmethod
    def _validated_info(info: dict) -> dict[str, str]:
        clean = {}
        for field in _COMPARED_FIELDS:
            value = info.get(field)
            if not isinstance(value, str):
                raise _Rejected("ME_ID_MALFORMED")
            clean[field] = value
        if not _DID.fullmatch(clean["did"]) or clean["kycLevel"] not in KYC_LEVELS:
            raise _Rejected("ME_ID_MALFORMED")
        return clean
