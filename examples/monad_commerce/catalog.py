"""Showcase catalog for the local operator page and its MCP node.

Lists extra first-party services next to the CSV reconciliation report and
delivers each from its own loopback merchant. The Marketplace only lists,
quotes and delivers; whether a service can be paid for is decided by Core's
resource allowlist and the KMS signer's price allowlist. Without the
deployment's multi-service opt-in both keep the single reconciliation
service, so the extra services are quoted but Core denies payment. The
"outside" service is never allowlisted, so its refusal can always be shown.

Used only by ``public_market_worker``; the hosted runtime is unaffected.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import httpx

from agentonomy_commerce.runtime import OFFERING_ID, RESOURCE, USER_ID, digest, reconcile_csv
from agentonomy_commerce.transport import LoopbackMerchantTransport
from shared.models import PaymentOption, ServiceOffering

from examples.monad_commerce.catalog_ids import (
    MANDATED_RESOURCE, MERCHANT_BASE, OUTSIDE_SERVICES, SHOWCASE_SERVICES,
)
from examples.monad_commerce.merchant import BudgetMerchant
from examples.monad_commerce.public_runtime import PublicCommerceRuntime
from examples.monad_commerce.showcase_services import SERVICE_FUNCTIONS

assert MANDATED_RESOURCE == RESOURCE and RESOURCE.rsplit("/", 1)[0] == MERCHANT_BASE
CSV_INPUT = "CSV: transaction_id,date,description,amount,currency,category"
LISTED_SERVICES = (*SHOWCASE_SERVICES, *OUTSIDE_SERVICES)
SHOWCASE_IDS = frozenset(service["offering_id"] for service in LISTED_SERVICES)


def _price(amount_atomic: str) -> Decimal:
    return Decimal(amount_atomic).scaleb(-6).normalize()


class RoutingMerchantTransport(httpx.BaseTransport):
    """Route each configured logical resource to its own loopback merchant.

    Any other URL fails closed, exactly like the single-resource transport.
    """

    def __init__(self, routes: dict[str, LoopbackMerchantTransport]):
        self.routes = dict(routes)

    def handle_request(self, request):
        route = self.routes.get(str(request.url))
        if route is None:
            raise ValueError("unconfigured merchant resource")
        return route.handle_request(request)

    def close(self):
        for route in self.routes.values():
            route.close()


class ShowcaseCatalogMixin:
    """Adds the showcase services to a commerce runtime's catalog and merchants."""

    def _register_catalog(self):
        provider, offerings = super()._register_catalog()
        mode = provider.metadata.get("settlement_mode")
        verified_at = datetime.now(UTC)
        extras = []
        for service in LISTED_SERVICES:
            offering = ServiceOffering(
                offering_id=service["offering_id"], provider_id=provider.provider_id,
                source="agentonomy_review", source_id=f"POST {service['endpoint']}",
                name=service["name"], endpoint=service["endpoint"], method="POST",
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

    def _build_merchant_transport(self):
        """Start one loopback merchant per deliverable showcase service.

        Each merchant verifies Core's signed receipt for its own resource and
        the purchase's own quoted price, and replays a stored result on retry.
        The outside service has no merchant, so a request for it fails closed.
        """
        routes = {RESOURCE: super()._build_merchant_transport()}
        self._showcase_merchants = []
        for service in SHOWCASE_SERVICES:
            merchant = BudgetMerchant(
                self.state_dir / "merchant-showcase" / service["path"],
                receipt_secret=self._receipt_signing_key, network=self._network, token=self._asset,
                pay_to=self._pay_to, port=0, expected_input_hash=self._expected_input_hash,
                expected_payment=self._expected_payment, resource=service["endpoint"],
                settlement_mode=self.merchant.settlement_mode, service=SERVICE_FUNCTIONS[service["path"]],
            )
            merchant.__enter__()
            self._showcase_merchants.append(merchant)
            routes[service["endpoint"]] = LoopbackMerchantTransport(service["endpoint"], merchant.endpoint)
        return RoutingMerchantTransport(routes)

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            merchants, self._showcase_merchants = getattr(self, "_showcase_merchants", []), []
            for merchant in merchants:
                merchant.__exit__(exc_type, exc_value, traceback)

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
        """Merchant and resource allowlist Core enforces; None unless the
        owner's authorization is ready (not before onboarding, nor once it has
        expired or been revoked), since Core then refuses every payment."""
        try:
            if self.onboarding_status().get("phase") != "ready":
                return None
            snapshot = self.core.snapshot()
        except Exception:
            return None
        resources = snapshot.get("allowed_resources") or [snapshot.get("resource")]
        return snapshot.get("merchant_id"), frozenset(resources)

    def search(self, query=""):
        result = super().search(query)
        scope = self._mandate_scope()
        for item in result["items"]:
            item.setdefault("input_format", CSV_INPUT)
            offering = self.repository.active_offering(item["offering_id"])
            # Informational only: Core and the signer still decide every payment.
            item["within_mandate"] = bool(
                scope and offering is not None
                and offering.provider_id == scope[0] and offering.endpoint in scope[1])
        return result

    def snapshot(self):
        result = super().snapshot()
        result["merchant_deliveries"] += sum(
            merchant.delivery_count for merchant in getattr(self, "_showcase_merchants", []))
        return result


class ShowcaseCommerceRuntime(ShowcaseCatalogMixin, PublicCommerceRuntime):
    """Public operator runtime with the showcase catalog."""
