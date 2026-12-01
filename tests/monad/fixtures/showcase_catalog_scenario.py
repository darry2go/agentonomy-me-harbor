"""Local-Anvil scenario: the showcase catalog lists services outside the signed
mandate; Core refuses to pay for them while the mandated service still pays.

Runs the real external-wallet Core, BudgetExecutor contract, watcher and HTTP
merchant from ``external_wallet``; only the catalog mixin is added.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

import external_wallet
from examples.monad_commerce.catalog import SHOWCASE_IDS, ShowcaseCatalogMixin

CSV = (
    "transaction_id,date,description,amount,currency,category\n"
    "1,2026-10-03,Sale,10.00,USD,sales\n"
    "2,2026-10-03,Fee,-2.00,USD,fees\n"
)


class ShowcaseExternalRuntime(ShowcaseCatalogMixin, external_wallet.ExternalCommerceRuntime):
    pass


def main(tmp_path: Path) -> dict:
    external_wallet.ExternalCommerceRuntime = ShowcaseExternalRuntime
    with external_wallet.ExternalWalletHarness(tmp_path) as harness:
        runtime = harness.runtime
        items = runtime.search("")["items"]
        catalog = {item["offering_id"]: item for item in items}
        nonce_before = harness.relayer_latest_nonce()
        denied = []
        for offering_id in sorted(SHOWCASE_IDS):
            preview = runtime.preview(offering_id, CSV, "showcase-" + offering_id)
            first = runtime.execute(preview["preview_id"])
            again = runtime.execute(preview["preview_id"])
            denied.append({"offering_id": offering_id, "amount": preview["payment"]["amount_atomic"],
                           "first": [first["state"], first.get("reason_code"), first.get("settlement")],
                           "again": [again["state"], again.get("reason_code"), again["purchase_id"] == first["purchase_id"]]})
        nonce_after_denied = harness.relayer_latest_nonce()
        snapshot = runtime.snapshot()
        preview = runtime.preview("csv-reconciliation-v1", CSV, "showcase-mandated")
        paid = runtime.execute(preview["preview_id"])
        harness.assert_private_keys_never_persisted()
        return {
            "catalog": {key: {"within_mandate": value.get("within_mandate"), "price_usd": value.get("price_usd"),
                              "name": value.get("name"), "input_format": value.get("input_format")}
                        for key, value in catalog.items()},
            "denied": denied,
            "nonce": [nonce_before, nonce_after_denied, harness.relayer_latest_nonce()],
            "used": snapshot["used_amount_usdc"], "reserved": snapshot["reserved_amount_usdc"],
            "mandated_state": paid["state"],
        }


def mro() -> dict:
    from examples.monad_commerce.catalog import ShowcaseCommerceRuntime
    from examples.monad_commerce.hosted_market_runtime import HostedCommerceRuntime
    return {"hosted": ShowcaseCatalogMixin in HostedCommerceRuntime.__mro__,
            "showcase": ShowcaseCatalogMixin in ShowcaseCommerceRuntime.__mro__}


if __name__ == "__main__":
    mode, path = sys.argv[1], Path(sys.argv[2])
    print(json.dumps(mro() if mode == "mro" else main(path), default=str))
