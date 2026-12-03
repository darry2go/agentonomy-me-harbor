"""On ME testnet, new purchases require the payee to pass the ME ID check.

The check gates preview and the first execution only. An order whose payment
already started is never blocked, so a paid order can always be delivered.
No network access: the verifier and the marketplace are fakes."""
from __future__ import annotations

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from examples.monad_commerce import public_canary
from examples.monad_commerce.service_identity import IDENTITY_REFUSED

EVM = "http://118.175.0.249:8545"
COMET = "https://beta-hub-26657.explorer-testnet.me"
TOKEN, EXECUTOR, PAYEE = "0x" + "11" * 20, "0x" + "22" * 20, "0x" + "33" * 20
OWNER, EXECUTION, RELAYER = "0x" + "44" * 20, "0x" + "55" * 20, "0x" + "66" * 20


def _bootstrap(**extra):
    network = {"mode": "me_testnet", "chain_id": 400, "rpc_urls": [EVM, COMET], "token": TOKEN,
               "executor": EXECUTOR, "payee": PAYEE}
    deployment = network | {"owner": OWNER, "execution_signer": EXECUTION, "relayer": RELAYER}
    signer = {
        "profile": "temporary-runtime", "region": "ap-southeast-1", "account_id": "123456789012",
        "expected_role_arn": "arn:aws:iam::123456789012:role/agentonomy-dev-kms-runtime",
        "credential_directory": "/tmp/clink-kms-runtime",
        "execution_key_arn": "arn:aws:kms:ap-southeast-1:123456789012:key/11111111-1111-4111-8111-111111111111",
        "gas_key_arn": "arn:aws:kms:ap-southeast-1:123456789012:key/22222222-2222-4222-8222-222222222222",
        "scope": {"network": network, "owner": OWNER, "execution_address": EXECUTION,
                  "relayer_address": RELAYER, "nonce_min": 0, "nonce_max": 5},
    }
    return {"deployment": deployment, "signer_configuration": signer} | extra


def _identity(verified=True, **changes):
    value = {"verified": verified, "reason_code": None if verified else "ME_ID_NOT_BOUND",
             "network": "me_testnet", "me_id": "2611260361166" if verified else None,
             "me1_address": "me1xyz", "binding": "primary" if verified else None,
             "status": "DID_STATUS_ACTIVE" if verified else None,
             "kyc_level": "KYC_LEVEL_TWO" if verified else None, "min_kyc_level": "KYC_LEVEL_TWO",
             "region_id": "me_earth" if verified else None,
             "bound_evm_address": "0x" + "33" * 20, "observed_at": "2026-12-03T00:00:00Z",
             "source": "me_hub_rest:https://beta-hub-1317.explorer-testnet.me"}
    return value | changes


class Verifier:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        result = self.results[min(self.calls, len(self.results)) - 1]
        if isinstance(result, Exception):
            raise result
        return result


class Market:
    def __init__(self, existing=None):
        self.existing = existing
        self.calls = []

    def request(self, method, args=None):
        self.calls.append(method)
        if method == "purchase":
            if self.existing is None:
                raise RuntimeError("Operation unconfirmed; query the existing order before retrying")
            return self.existing
        if method == "preview":
            return {"preview_id": "preview_abc", "offering_id": args["offering_id"],
                    "payment": {"pay_to": PAYEE, "amount_atomic": "1000"}}
        if method in {"execute", "recover_purchase"}:
            return {"purchase_id": "purchase_abc", "preview_id": "preview_abc", "state": "delivered"}
        if method in {"snapshot", "onboarding_status"}:
            return {}
        if method == "search":
            return {"items": []}
        raise AssertionError(method)


def _canary(tmp_path, verifier, market=None, **extra):
    canary = public_canary.PublicCanary(tmp_path, _bootstrap(**extra), identity_verifier=verifier)
    canary.market = market or Market()
    return canary


PREVIEW = {"offering_id": "csv-reconciliation-v1", "csv_text": "x", "idempotency_key": "k" * 16}


def test_verified_payee_allows_preview_and_execute(tmp_path):
    canary = _canary(tmp_path, Verifier(_identity()))
    assert canary.request("preview", PREVIEW)["preview_id"] == "preview_abc"
    assert canary.request("execute", {"preview_id": "preview_abc"})["state"] == "delivered"
    assert canary.market.calls.count("preview") == 1 and canary.market.calls.count("execute") == 1


@pytest.mark.parametrize("method, args", [("preview", PREVIEW), ("execute", {"preview_id": "preview_abc"}),
                                          ("recover_purchase", {"purchase_id": "purchase_abc"})])
def test_unverified_payee_refuses_new_purchase_without_reaching_the_market(tmp_path, method, args):
    canary = _canary(tmp_path, Verifier(_identity(False)))
    result = canary.request(method, args)
    assert result["state"] == IDENTITY_REFUSED
    assert result["reason_code"] == "SERVICE_IDENTITY_UNVERIFIED"
    assert result["service_identity"]["reason_code"] == "ME_ID_NOT_BOUND"
    assert result["service_identity"]["verified"] is False
    assert method not in canary.market.calls


@pytest.mark.parametrize("verifier", [
    Verifier(RuntimeError("rest down")),
    Verifier(_identity(bound_evm_address="0x" + "99" * 20)),
    Verifier(_identity(network="monad_testnet")),
    Verifier(_identity(verified="yes")),
    Verifier("not a dict"),
])
def test_failed_or_inconsistent_identity_never_passes(tmp_path, verifier):
    canary = _canary(tmp_path, verifier)
    result = canary.request("preview", PREVIEW)
    assert result["state"] == IDENTITY_REFUSED and result["service_identity"]["verified"] is False
    assert "preview" not in canary.market.calls


@pytest.mark.parametrize("state", ["payment_submitted", "paid_but_undelivered", "delivered"])
@pytest.mark.parametrize("method, args", [("execute", {"preview_id": "preview_abc"}),
                                          ("recover_purchase", {"purchase_id": "purchase_abc"})])
def test_order_with_started_payment_is_never_blocked(tmp_path, state, method, args):
    existing = {"purchase_id": "purchase_abc", "preview_id": "preview_abc", "state": state}
    verifier = Verifier(RuntimeError("rest down"))
    canary = _canary(tmp_path, verifier, Market(existing))
    assert canary.request(method, args)["state"] == "delivered"
    assert method in canary.market.calls and verifier.calls == 0


def test_order_with_a_settlement_transaction_is_never_blocked(tmp_path):
    existing = {"purchase_id": "purchase_abc", "state": "failed",
                "settlement": {"transaction_hash": "0x" + "ab" * 32}}
    canary = _canary(tmp_path, Verifier(_identity(False)), Market(existing))
    assert canary.request("execute", {"preview_id": "preview_abc"})["state"] == "delivered"


def test_unpaid_existing_order_still_needs_identity(tmp_path):
    existing = {"purchase_id": "purchase_abc", "state": "confirmation_required"}
    canary = _canary(tmp_path, Verifier(_identity(False)), Market(existing))
    assert canary.request("execute", {"preview_id": "preview_abc"})["state"] == IDENTITY_REFUSED


def test_preview_for_another_receiver_is_refused(tmp_path):
    class OtherPayee(Market):
        def request(self, method, args=None):
            value = super().request(method, args)
            if method == "preview":
                value["payment"]["pay_to"] = "0x" + "99" * 20
            return value
    canary = _canary(tmp_path, Verifier(_identity()), OtherPayee())
    result = canary.request("preview", PREVIEW)
    assert result["state"] == IDENTITY_REFUSED
    assert result["service_identity"]["reason_code"] == "ME_ID_PAYEE_MISMATCH"


def test_every_new_purchase_step_checks_again(tmp_path):
    verifier = Verifier(_identity(), _identity(False))
    canary = _canary(tmp_path, verifier)
    assert canary.request("preview", PREVIEW)["preview_id"] == "preview_abc"
    assert canary.request("execute", {"preview_id": "preview_abc"})["state"] == IDENTITY_REFUSED
    assert verifier.calls == 2


def test_status_and_search_show_a_recent_identity_without_rechecking_each_time(tmp_path):
    verifier = Verifier(_identity())
    canary = _canary(tmp_path, verifier)
    canary.market = Market()
    first, second = canary.status(), canary.status()
    assert first["service_identity"]["me_id"] == "2611260361166"
    assert first["service_identity"]["kyc_level"] == "KYC_LEVEL_TWO"
    assert second["service_identity"] == first["service_identity"]
    assert verifier.calls == 1
    assert canary.request("search", {"query": ""})["service_identity"]["verified"] is True
    assert verifier.calls == 1


def test_public_identity_has_no_internal_fields(tmp_path):
    canary = _canary(tmp_path, Verifier(_identity(extra_internal="x")))
    identity = canary.status()["service_identity"]
    assert set(identity) == {"verified", "reason_code", "network", "me_id", "me1_address", "binding",
                             "status", "kyc_level", "min_kyc_level", "region_id", "payee",
                             "observed_at", "source"}


def test_identity_options_are_validated(tmp_path):
    canary = public_canary.PublicCanary(tmp_path, _bootstrap(metaearth_identity={
        "min_kyc_level": "KYC_LEVEL_ONE", "expected_me_id": "2611260361166"}))
    config = canary.identity_guard.config
    assert (config.min_kyc_level, config.expected_me_id, config.payee_evm_address.lower()) == (
        "KYC_LEVEL_ONE", "2611260361166", PAYEE)
    for bad in ({"min_kyc_level": "KYC_LEVEL_NONE"}, {"unknown": 1}, {"payee_evm_address": PAYEE}, "x",
                {"rest_url": "http://example.test"}):
        with pytest.raises(ValueError):
            public_canary.PublicCanary(tmp_path, _bootstrap(metaearth_identity=bad))
    with pytest.raises(ValueError):
        public_canary.PublicCanary(tmp_path, _bootstrap(other=1))


# --- operator API and MCP pass the refusal through -------------------------------------

class ApiRuntime:
    def __init__(self, result):
        self.result = result

    def __enter__(self): return self
    def __exit__(self, *_): return None

    def request(self, method, args=None):
        return self.result


def _client(result):
    from examples.monad_commerce.public_api import create_app
    client = TestClient(create_app(runtime_factory=lambda: ApiRuntime(result)), base_url="http://127.0.0.1:8091")
    client.__enter__()
    headers = {"origin": "http://127.0.0.1:8091"}
    client.post("/api/session", json={}, headers=headers)
    return client, headers


REFUSAL = {"state": IDENTITY_REFUSED, "reason_code": "SERVICE_IDENTITY_UNVERIFIED",
           "offering_id": "csv-reconciliation-v1", "service_identity": {"verified": False, "reason_code": "ME_ID_NOT_BOUND"},
           "internal": "secret"}


def test_api_returns_the_refusal_reason_for_preview_and_execute():
    client, headers = _client(REFUSAL)
    try:
        preview = client.post("/api/preview", json=PREVIEW, headers=headers).json()
        execute = client.post("/api/execute", json={"preview_id": "preview_abc"}, headers=headers).json()
        for value in (preview, execute):
            assert value["state"] == IDENTITY_REFUSED
            assert value["reason_code"] == "SERVICE_IDENTITY_UNVERIFIED"
            assert value["service_identity"]["reason_code"] == "ME_ID_NOT_BOUND"
            assert "internal" not in value
        assert client.get("/api/activity").json()["activities"] == []
    finally:
        client.__exit__(None, None, None)


def test_mcp_preview_keeps_the_refusal_reason():
    from examples.monad_commerce.public_node import PublicMarketplaceClient

    class Runtime:
        def request(self, method, args=None):
            return REFUSAL

        def execute(self, preview_id):
            return REFUSAL

    client = PublicMarketplaceClient(Runtime())
    for name, args in (("create_clink_purchase_preview", PREVIEW), ("execute_clink_purchase", {"preview_id": "p"})):
        result = asyncio.run(client.call_tool(name, args))
        value = json.loads(result.content[0].text)
        assert value["reason_code"] == "SERVICE_IDENTITY_UNVERIFIED"
        assert value["service_identity"]["reason_code"] == "ME_ID_NOT_BOUND"
        assert "internal" not in value
