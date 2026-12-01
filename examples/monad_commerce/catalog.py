"""Showcase catalog for the local operator page and its MCP node.

Lists extra first-party services next to the CSV reconciliation report. The
Marketplace only lists and quotes them; whether one can be paid for is decided
by Core against the owner's signed mandate (merchant, resource, amount). With
the current single-resource mandate these services are quoted but Core denies
payment, so the page can show the agent's boundary. Nothing here grants scope.

Used only by ``public_market_worker``; the hosted runtime is unaffected.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from agentonomy_commerce.runtime import OFFERING_ID, RESOURCE, USER_ID, digest, reconcile_csv
from shared.models import PaymentOption, ServiceOffering

from examples.monad_commerce.catalog_ids import SHOWCASE_OFFERING_IDS
from examples.monad_commerce.public_runtime import PublicCommerceRuntime

MERCHANT_BASE = RESOURCE.rsplit("/", 1)[0]
CSV_INPUT = "CSV: transaction_id,date,description,amount,currency,category"

# Same transaction CSV input as the reconciliation report; prices in TestUSD
# atomic units (6 decimals).
SHOWCASE_SERVICES = (
    {
        "offering_id": "cashflow-summary-v1",
        "name": "Monthly cash-flow summary",
        "description": "Summarise income, expense and net cash flow per month from transaction CSV. "
                       "No financial advice.",
        "path": "cashflow",
        "amount_atomic": "2000",
        "tags": ["csv", "cashflow", "summary", "commerce"],
    },
    {
        "offering_id": "anomaly-audit-v1",
        "name": "Duplicate and anomaly audit",
        "description": "Flag duplicate transactions, unusual amounts and currency mismatches in transaction CSV.",
        "path": "audit",
        "amount_atomic": "3000",
        "tags": ["csv", "audit", "anomaly", "commerce"],
    },
    {
        "offering_id": "category-insights-v1",
        "name": "Category spend insights",
        "description": "Rank spending categories and their share of total expense from transaction CSV.",
        "path": "insights",
        "amount_atomic": "5000",
        "tags": ["csv", "category", "insights", "commerce"],
    },
)
SHOWCASE_IDS = frozenset(service["offering_id"] for service in SHOWCASE_SERVICES)
assert SHOWCASE_IDS == frozenset(SHOWCASE_OFFERING_IDS)


def _price(amount_atomic: str) -> Decimal:
    return Decimal(amount_atomic).scaleb(-6).normalize()


class ShowcaseCatalogMixin:
    """Adds the showcase services to a commerce runtime's catalog."""

    def _register_catalog(self):
        provider, offerings = super()._register_catalog()
        mode = provider.metadata.get("settlement_mode")
        verified_at = datetime.now(UTC)
        extras = []
        for service in SHOWCASE_SERVICES:
            offering = ServiceOffering(
                offering_id=service["offering_id"], provider_id=provider.provider_id,
                source="agentonomy_review", source_id=f"POST {MERCHANT_BASE}/{service['path']}",
                name=service["name"], endpoint=f"{MERCHANT_BASE}/{service['path']}", method="POST",
                description=service["description"],
                input_schema={"type": "object", "required": ["csv_text"], "additionalProperties": False,
                              "properties": {"csv_text": {"type": "string", "maxLength": 131072}}},
                output_schema={"type": "object"},
                tags=service["tags"], status="verified",
                metadata={"trust_tier": "clink_verified", "verification_source": "first_party_review_service",
                          "settlement_mode": mode, "service_transport": "http", "showcase": True},
                payment_options=[PaymentOption(
                    scheme="exact", network=self._network, asset=self._asset,
                    amount_atomic=service["amount_atomic"], pay_to=self._pay_to,
                    price_usd=_price(service["amount_atomic"]),
                    metadata={"token": "TestUSD", "simulation": False})],
            )
            self.repository.upsert_offering(offering, verified_at=verified_at)
            extras.append(offering)
        return provider, (*offerings, *extras)

    def preview(self, offering_id, csv_text, idempotency_key):
        if offering_id == OFFERING_ID or offering_id not in SHOWCASE_IDS:
            return super().preview(offering_id, csv_text, idempotency_key)
        # Same quote path as the reconciliation report: validate the CSV, fix
        # the quote, never pay. Payment authority stays with Core at execute.
        self._require_started()
        reconcile_csv(csv_text)
        service_input = {"csv_text": csv_text}
        request_hash = digest({"offering_id": offering_id, "service_input": service_input})
        cache_key = "preview_request:" + idempotency_key
        previous = self.store.get(cache_key)
        if previous is not None:
            if previous["request_hash"] != request_hash:
                raise ValueError("idempotency_conflict")
            preview = self.repository.get_preview(previous["preview_id"])
            if preview is None:
                raise RuntimeError("persisted preview reference is missing")
            return preview.model_dump(mode="json")
        preview = self.purchases.create_preview(user_id=USER_ID, offering_id=offering_id,
                                                service_input=service_input)
        self.store.set(cache_key, {"request_hash": request_hash, "preview_id": preview.preview_id}, 30 * 86400)
        return preview.model_dump(mode="json")

    def _mandate_scope(self):
        """Merchant and resource of Core's signed mandate; None before onboarding."""
        try:
            snapshot = self.core.snapshot()
        except Exception:
            return None
        return snapshot.get("merchant_id"), snapshot.get("resource")

    def search(self, query=""):
        result = super().search(query)
        scope = self._mandate_scope()
        amount = self._service_payment_terms["amount_atomic"]
        for item in result["items"]:
            item.setdefault("input_format", CSV_INPUT)
            offering = self.repository.active_offering(item["offering_id"])
            # Informational only: Core and the signer still decide every payment.
            item["within_mandate"] = bool(
                scope and offering is not None
                and (offering.provider_id, offering.endpoint) == scope
                and offering.payment_options[0].amount_atomic == amount)
        return result


class ShowcaseCommerceRuntime(ShowcaseCatalogMixin, PublicCommerceRuntime):
    """Public operator runtime with the showcase catalog."""
