"""Local-Anvil scenario: with the multi-service opt-in, every allowlisted
service pays exactly once and delivers its own result; the outside service is
still refused with nothing broadcast; retries never pay again.

Runs the real external-wallet Core, BudgetExecutor contract, watcher, scoped
fake-KMS signer and HTTP merchants. The only test seam is how the Core worker
builds its signer scope (extra prices) and Core (resource allowlist), the same
derivation ``public_worker`` uses.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

from eth_utils import keccak

from external_wallet import ROOT, ExternalCommerceRuntime, ExternalCoreBridge, ExternalWalletHarness
from examples.monad_commerce.catalog import ShowcaseCatalogMixin
from examples.monad_commerce.catalog_ids import OUTSIDE_OFFERING_IDS, SHOWCASE_SERVICES

CSV = (
    "transaction_id,date,description,amount,currency,category\n"
    "1,2026-10-03,Client invoice,1200.00,USD,sales\n"
    "2,2026-10-05,Cloud hosting,-80.00,USD,software\n"
    "3,2026-10-05,Cloud hosting,-80.00,USD,software\n"
    "4,2026-11-21,Laptop,-2400.00,USD,equipment\n"
)
CSV_PRICE_ATOMIC = 1000
EXTRA_PRICES = tuple(sorted(int(service["amount_atomic"]) for service in SHOWCASE_SERVICES))

_WORKER = r'''
import sys
import external_core_worker as worker
from examples.monad_commerce.catalog_ids import core_allowed_resources

price = int(sys.argv[2])
extras = tuple(int(value) for value in sys.argv[3].split(",") if value)
scope_type, core_type = worker.SigningScope, worker.ExternalWalletCore
built = {}


def configured_scope(**kwargs):
    built["scope"] = scope_type(**kwargs, service_amount_atomic=price,
                                extra_service_amounts_atomic=extras)
    return built["scope"]


def configured_core(*args, **kwargs):
    return core_type(*args, **kwargs, allowed_resources=core_allowed_resources(built["scope"]))


worker.SigningScope = configured_scope
worker.ExternalWalletCore = configured_core
sys.argv = [sys.argv[0], sys.argv[1]]
raise SystemExit(worker.main())
'''


class MultiServiceCoreBridge(ExternalCoreBridge):
    extras: tuple[int, ...] = EXTRA_PRICES

    def _start(self) -> None:
        if self._broken is not None:
            raise RuntimeError("external Core channel is unavailable")
        if self.process is not None:
            return
        env = {key: value for key, value in os.environ.items() if key in {"PATH", "SYSTEMROOT", "TMPDIR", "LANG", "LC_ALL"}}
        env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "apps" / "marketplace"), str(ROOT), str(ROOT / "apps" / "core"),
                                             str(Path(__file__).resolve().parent)))
        env["PYTHONUNBUFFERED"] = "1"
        self.process = subprocess.Popen(
            [sys.executable, "-c", _WORKER, str(self.state_dir), str(CSV_PRICE_ATOMIC),
             ",".join(str(value) for value in self.extras)],
            cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr, text=True, bufsize=1)
        startup = {"deployment": self.bootstrap, "execution_private_key": self._execution_private_key,
                   "gas_private_key": self._gas_private_key}
        assert self.process.stdin is not None
        self.process.stdin.write(json.dumps(startup, separators=(",", ":")) + "\n")
        self.process.stdin.flush()


class MultiServiceRuntime(ShowcaseCatalogMixin, ExternalCommerceRuntime):
    def __init__(self, state_dir, merchant_port, deployment, execution_private_key, gas_private_key,
                 fail_next_delivery=False):
        super().__init__(state_dir, merchant_port, deployment, execution_private_key, gas_private_key,
                         fail_next_delivery)
        self._configure_service_price({"signer_configuration": {"scope": {"service_amount_atomic": CSV_PRICE_ATOMIC}}})
        self.core = MultiServiceCoreBridge(state_dir, deployment, execution_private_key, gas_private_key)


class MultiServiceHarness(ExternalWalletHarness):
    def _start_runtime(self) -> None:
        self.runtime = MultiServiceRuntime(self.state_dir, self._free_port(), self.deployment,
                                           self._execution_private_key, self._gas_private_key, self.fail_next_delivery)
        self.runtime.__enter__()


def _balance(harness, owner: str) -> int:
    data = "0x" + (keccak(text="balanceOf(address)")[:4] + bytes.fromhex(owner[2:]).rjust(32, b"\0")).hex()
    return int(harness.chain.rpc.call("eth_call", [{"to": harness.chain.token, "data": data}, "latest"]), 16)


def main(tmp_path: Path) -> dict:
    with MultiServiceHarness(tmp_path) as harness:
        runtime = harness.runtime
        catalog = {item["offering_id"]: item for item in runtime.search("")["items"]}
        owner_before = _balance(harness, harness.chain.owner.address)
        nonce_before = harness.relayer_latest_nonce()

        outside = []
        for offering_id in OUTSIDE_OFFERING_IDS:
            preview = runtime.preview(offering_id, CSV, "outside-" + offering_id)
            result = runtime.execute(preview["preview_id"])
            outside.append([result["state"], result.get("reason_code"), result.get("settlement")])
        nonce_after_outside = harness.relayer_latest_nonce()

        bought = {}
        previews = {}
        for offering_id in ["csv-reconciliation-v1", *(service["offering_id"] for service in SHOWCASE_SERVICES)]:
            preview = runtime.preview(offering_id, CSV, "buy-" + offering_id)
            previews[offering_id] = preview["preview_id"]
            submitted = runtime.execute(preview["preview_id"])
            harness.chain.mine(5)
            delivered = runtime.execute(preview["preview_id"])
            bought[offering_id] = {
                "amount": preview["payment"]["amount_atomic"], "submitted": submitted["state"],
                "state": delivered["state"], "verified": delivered["settlement"].get("verified"),
                "paid": delivered["settlement"].get("amount_atomic"),
                "tx": delivered["settlement"].get("transaction_hash"),
                "result_keys": sorted(delivered.get("service_result") or {}),
                "result": delivered.get("service_result"),
            }
        nonce_after_buys = harness.relayer_latest_nonce()

        harness.restart_runtime()
        runtime = harness.runtime
        replays = {key: runtime.execute(preview_id) for key, preview_id in previews.items()}
        snapshot = runtime.snapshot()
        harness.assert_private_keys_never_persisted()
        return {
            "catalog": {key: value.get("within_mandate") for key, value in catalog.items()},
            "outside": outside,
            "bought": bought,
            "replays": {key: [value["state"], value["settlement"].get("transaction_hash")] for key, value in replays.items()},
            "nonce": [nonce_before, nonce_after_outside, nonce_after_buys, harness.relayer_latest_nonce()],
            "owner_spent": owner_before - _balance(harness, harness.chain.owner.address),
            "used": snapshot["used_amount_usdc"], "reserved": snapshot["reserved_amount_usdc"],
            "deliveries": snapshot["merchant_deliveries"],
        }


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1])), default=str))
