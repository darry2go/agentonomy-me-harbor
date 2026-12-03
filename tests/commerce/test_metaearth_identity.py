"""ME ID seller identity check: fail closed, fake transport only, no testnet access."""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from eth_utils import to_checksum_address

from agentonomy_commerce.metaearth_identity import (
    DEFAULT_REST_URL, MetaEarthIdentityConfig, MetaEarthIdentityVerifier, evm_to_me1,
)

PAYEE = "0xaea0b8fe6db86df1efc16cf249340c1c37732ab9"
PAYEE_ME1 = "me146st3lndhpklrm7pdneyjdqvrsmhx24egwmavj"
OTHER_ME1 = "me1q6r9qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"
DID = "2611260361166"
NOW = "2026-12-03T00:00:00Z"
NOT_FOUND = (500, json.dumps({"code": 13, "message": "did not found", "details": []}).encode())


def _info(**changes):
    info = {"did": DID, "address": PAYEE_ME1, "pubkey": "{}", "status": "DID_STATUS_ACTIVE",
            "regionId": "me_earth", "kycLevel": "KYC_LEVEL_TWO", "sub_account": ""}
    info.update(changes)
    return info


def _ok(info):
    return 200, json.dumps({"info": info}).encode()


class FakeRest:
    def __init__(self, primary=NOT_FOUND, sub=NOT_FOUND, did_info=None):
        self.routes = {"/metaearth/kyc/DID": primary, "/metaearth/kyc/QuerySubAccountDidResponse": sub,
                       "/metaearth/did/didInfo": did_info}
        self.calls = []

    def __call__(self, method, url, body, timeout):
        self.calls.append((method, url, body, timeout))
        parts = urlsplit(url)
        assert f"{parts.scheme}://{parts.netloc}" == DEFAULT_REST_URL
        route = self.routes[parts.path]
        if isinstance(route, Exception):
            raise route
        if route is None:
            raise AssertionError("unexpected route " + parts.path)
        return route


def _verify(rest, **config):
    settings = {"payee_evm_address": PAYEE, **config}
    return MetaEarthIdentityVerifier(MetaEarthIdentityConfig(**settings), transport=rest, clock=lambda: NOW,
                                     sleep=lambda seconds: None).verify()


def test_evm_address_maps_to_the_same_bytes_under_the_me_prefix():
    assert evm_to_me1(PAYEE) == PAYEE_ME1
    assert evm_to_me1(PAYEE.upper().replace("0X", "0x")) == PAYEE_ME1


def test_primary_address_with_enough_kyc_is_verified():
    rest = FakeRest(primary=_ok(_info()), did_info=_ok(_info()))
    result = _verify(rest)
    assert result == {
        "verified": True, "reason_code": None, "network": "me_testnet", "me_id": DID,
        "me1_address": PAYEE_ME1, "binding": "primary", "status": "DID_STATUS_ACTIVE",
        "kyc_level": "KYC_LEVEL_TWO", "min_kyc_level": "KYC_LEVEL_TWO", "region_id": "me_earth",
        "bound_evm_address": to_checksum_address(PAYEE), "observed_at": NOW,
        "source": "me_hub_rest:" + DEFAULT_REST_URL,
    }
    for method, url, body, timeout in rest.calls:
        assert method == "GET" and body is None and timeout == 10.0
    assert parse_qs(urlsplit(rest.calls[0][1]).query) == {"address": [PAYEE_ME1]}
    assert parse_qs(urlsplit(rest.calls[-1][1]).query) == {"did": [DID]}


def test_sub_account_binding_is_verified_when_no_primary_did_exists():
    info = _info(address=OTHER_ME1, sub_account=PAYEE_ME1)
    rest = FakeRest(sub=_ok(info), did_info=_ok(info))
    result = _verify(rest)
    assert result["verified"] is True and result["binding"] == "sub_account"
    assert parse_qs(urlsplit(rest.calls[1][1]).query) == {"sub_account": [PAYEE_ME1]}


def test_unbound_payee_is_refused():
    result = _verify(FakeRest())
    assert result["verified"] is False and result["reason_code"] == "ME_ID_NOT_BOUND"
    assert result["me_id"] is None and result["me1_address"] == PAYEE_ME1


@pytest.mark.parametrize("status", ["DID_STATUS_INACTIVE", "DID_STATUS_REVOKED", ""])
def test_inactive_me_id_is_refused(status):
    info = _info(status=status)
    result = _verify(FakeRest(primary=_ok(info), did_info=_ok(info)))
    assert result["verified"] is False and result["reason_code"] == "ME_ID_INACTIVE"


def test_kyc_below_threshold_is_refused_and_threshold_is_configurable():
    info = _info(kycLevel="KYC_LEVEL_ONE")
    low = _verify(FakeRest(primary=_ok(info), did_info=_ok(info)))
    assert low["verified"] is False and low["reason_code"] == "ME_ID_KYC_INSUFFICIENT"
    assert low["kyc_level"] == "KYC_LEVEL_ONE"
    relaxed = _verify(FakeRest(primary=_ok(info), did_info=_ok(info)), min_kyc_level="KYC_LEVEL_ONE")
    assert relaxed["verified"] is True and relaxed["min_kyc_level"] == "KYC_LEVEL_ONE"
    strict = _verify(FakeRest(primary=_ok(_info()), did_info=_ok(_info())), min_kyc_level="KYC_LEVEL_THREE")
    assert strict["reason_code"] == "ME_ID_KYC_INSUFFICIENT"


@pytest.mark.parametrize("level", ["KYC_LEVEL_NONE", "KYC_LEVEL_SIX", "2", None])
def test_unknown_or_none_kyc_level_is_refused(level):
    info = _info(kycLevel=level)
    result = _verify(FakeRest(primary=_ok(info), did_info=_ok(info)))
    assert result["verified"] is False
    assert result["reason_code"] in {"ME_ID_KYC_INSUFFICIENT", "ME_ID_MALFORMED"}


def test_expected_me_id_must_match():
    result = _verify(FakeRest(primary=_ok(_info()), did_info=_ok(_info())), expected_me_id="1788228745701")
    assert result["verified"] is False and result["reason_code"] == "ME_ID_MISMATCH"
    assert _verify(FakeRest(primary=_ok(_info()), did_info=_ok(_info())), expected_me_id=DID)["verified"] is True


def test_response_for_another_address_is_refused():
    info = _info(address=OTHER_ME1)
    result = _verify(FakeRest(primary=_ok(info), did_info=_ok(info)))
    assert result["verified"] is False and result["reason_code"] == "ME_ID_BINDING_MISMATCH"
    sub = _info(address=OTHER_ME1, sub_account=OTHER_ME1)
    assert _verify(FakeRest(sub=_ok(sub), did_info=_ok(sub)))["reason_code"] == "ME_ID_BINDING_MISMATCH"


@pytest.mark.parametrize("changes", [{"kycLevel": "KYC_LEVEL_ONE"}, {"status": "DID_STATUS_INACTIVE"},
                                     {"address": OTHER_ME1}, {"did": "99"}, {"sub_account": OTHER_ME1}])
def test_did_info_reread_must_agree(changes):
    result = _verify(FakeRest(primary=_ok(_info()), did_info=_ok(_info(**changes))))
    assert result["verified"] is False and result["reason_code"] == "ME_ID_INCONSISTENT"


@pytest.mark.parametrize("rest", [
    FakeRest(primary=OSError("reset")),
    FakeRest(primary=(500, json.dumps({"code": 2, "message": "internal"}).encode())),
    FakeRest(primary=(502, b"")),
    FakeRest(primary=(200, b"not json")),
    FakeRest(primary=(200, b"[]")),
    FakeRest(primary=(200, json.dumps({"info": "x"}).encode())),
    FakeRest(primary=NOT_FOUND, sub=OSError("timeout")),
    FakeRest(primary=NOT_FOUND, sub=(503, b"")),
    FakeRest(primary=_ok(_info()), did_info=OSError("reset")),
    FakeRest(primary=_ok(_info()), did_info=NOT_FOUND),
])
def test_transport_or_server_failure_is_unavailable_never_a_pass(rest):
    result = _verify(rest)
    assert result["verified"] is False
    assert result["reason_code"] in {"ME_ID_UNAVAILABLE", "ME_ID_MALFORMED", "ME_ID_INCONSISTENT"}
    assert result["reason_code"] != "ME_ID_NOT_BOUND"


def test_transport_failures_use_the_unavailable_code():
    assert _verify(FakeRest(primary=OSError("reset")))["reason_code"] == "ME_ID_UNAVAILABLE"
    assert _verify(FakeRest(primary=NOT_FOUND, sub=(503, b"")))["reason_code"] == "ME_ID_UNAVAILABLE"


def test_oversized_response_is_refused():
    big = (200, b'{"info":' + b" " * (300 * 1024) + b"}")
    assert _verify(FakeRest(primary=big))["verified"] is False


def test_malformed_did_is_refused():
    info = _info(did="0x12")
    result = _verify(FakeRest(primary=_ok(info), did_info=_ok(info)))
    assert result["verified"] is False and result["reason_code"] == "ME_ID_MALFORMED"


@pytest.mark.parametrize("changes", [
    {"rest_url": "http://beta-hub-1317.explorer-testnet.me"},
    {"rest_url": "https://beta-hub-1317.explorer-testnet.me/path"},
    {"rest_url": "https://user:pw@beta-hub-1317.explorer-testnet.me"},
    {"payee_evm_address": "0x1234"},
    {"payee_evm_address": 7},
    {"min_kyc_level": "KYC_LEVEL_NONE"},
    {"min_kyc_level": "TWO"},
    {"expected_me_id": "abc"},
    {"network": "me_mainnet"},
    {"timeout": 0},
    {"timeout": 120},
])
def test_configuration_is_validated(changes):
    with pytest.raises(ValueError):
        MetaEarthIdentityConfig(**{"payee_evm_address": PAYEE, **changes})


def test_verify_never_raises_on_unexpected_transport_errors():
    class Boom(Exception):
        pass
    result = _verify(FakeRest(primary=Boom("x")))
    assert result["verified"] is False and result["reason_code"] == "ME_ID_UNAVAILABLE"


class Flaky(FakeRest):
    """Fails the first ``failures`` calls of every route, then answers."""

    def __init__(self, failures, failure, **routes):
        super().__init__(**routes)
        self.failures, self.failure, self.seen = failures, failure, {}

    def __call__(self, method, url, body, timeout):
        path = urlsplit(url).path
        self.seen[path] = self.seen.get(path, 0) + 1
        if self.seen[path] <= self.failures:
            self.calls.append((method, url, body, timeout))
            if isinstance(self.failure, Exception):
                raise self.failure
            return self.failure
        return super().__call__(method, url, body, timeout)


@pytest.mark.parametrize("failure", [OSError("reset"), (502, b""), (503, b""),
                                     (500, json.dumps({"code": 2}).encode())])
def test_transient_failures_are_retried_a_bounded_number_of_times(failure):
    rest = Flaky(2, failure, primary=_ok(_info()), did_info=_ok(_info()))
    assert _verify(rest)["verified"] is True
    always = Flaky(99, failure, primary=_ok(_info()), did_info=_ok(_info()))
    result = _verify(always)
    assert result["verified"] is False and result["reason_code"] == "ME_ID_UNAVAILABLE"
    assert len(always.calls) == 3


def test_not_found_and_malformed_answers_are_not_retried():
    rest = FakeRest()
    assert _verify(rest)["reason_code"] == "ME_ID_NOT_BOUND"
    assert len(rest.calls) == 2
    malformed = FakeRest(primary=(200, b"not json"))
    _verify(malformed)
    assert len(malformed.calls) == 1


def test_retries_wait_between_attempts():
    waits = []
    rest = Flaky(2, OSError("reset"), primary=_ok(_info()), did_info=_ok(_info()))
    verifier = MetaEarthIdentityVerifier(MetaEarthIdentityConfig(payee_evm_address=PAYEE), transport=rest,
                                         clock=lambda: NOW, sleep=waits.append)
    assert verifier.verify()["verified"] is True
    assert waits == [0.5, 1.0, 0.5, 1.0]  # per request: the lookup and the re-read each retried twice
