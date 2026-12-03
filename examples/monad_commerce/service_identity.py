"""ME testnet seller identity gate for the operator composition.

On ``me_testnet`` every *new* purchase step (preview, first execution, recovery
of an unpaid order) first requires a fresh, verified ME ID for the configured
payee. Anything else (a REST failure, a malformed or inconsistent result, a
result for another payee) refuses with ``SERVICE_IDENTITY_UNVERIFIED`` and the
marketplace is never reached. An order whose payment already started is never
gated: identity only decides whether new money may move, and blocking a paid
order would strand it.
"""
from __future__ import annotations

from collections.abc import Callable
import time

from agentonomy_commerce.metaearth_identity import MetaEarthIdentityConfig, MetaEarthIdentityVerifier

IDENTITY_REFUSED = "identity_refused"
REFUSAL_CODE = "SERVICE_IDENTITY_UNVERIFIED"
PAYMENT_STARTED_STATES = frozenset({"payment_submitted", "paid_but_undelivered", "delivered"})
_OPTION_KEYS = frozenset({"min_kyc_level", "expected_me_id", "rest_url", "timeout"})
_PUBLIC_FIELDS = ("verified", "reason_code", "network", "me_id", "me1_address", "binding", "status",
                  "kyc_level", "min_kyc_level", "region_id", "observed_at", "source")
_STATUS_MAX_AGE = 60.0


def refusal(identity: dict, **ids) -> dict:
    """The only shape a refused step returns; every field is public."""
    return {"state": IDENTITY_REFUSED, "reason_code": REFUSAL_CODE,
            **{key: value for key, value in ids.items() if isinstance(value, str)},
            "service_identity": identity}


def public_refusal(value) -> dict | None:
    """Return a refusal reduced to its public fields, or None for anything else."""
    if not isinstance(value, dict) or value.get("state") != IDENTITY_REFUSED:
        return None
    allowed = {"state", "reason_code", "offering_id", "preview_id", "purchase_id", "service_identity"}
    return {key: item for key, item in value.items() if key in allowed}


class MetaEarthIdentityGuard:
    def __init__(self, network, options=None, *, verifier: Callable[[], dict] | None = None,
                 monotonic: Callable[[], float] = time.monotonic):
        options = {} if options is None else options
        if not isinstance(options, dict) or not set(options) <= _OPTION_KEYS:
            raise ValueError("metaearth_identity options are outside scope")
        self.network = network
        self.config = MetaEarthIdentityConfig(payee_evm_address=network.payee, **options)
        self._verify = verifier or MetaEarthIdentityVerifier(self.config).verify
        self._monotonic = monotonic
        self._last: tuple[float, dict] | None = None

    def _public(self, value) -> dict:
        payee = self.network.payee
        if not isinstance(value, dict):
            return self._failed("ME_ID_UNAVAILABLE")
        identity = {key: value.get(key) for key in _PUBLIC_FIELDS} | {"payee": payee}
        if value.get("verified") is not True:
            identity["verified"] = False
            identity["reason_code"] = identity.get("reason_code") or "ME_ID_UNAVAILABLE"
        elif (value.get("network") != "me_testnet" or not isinstance(value.get("bound_evm_address"), str)
              or value["bound_evm_address"].lower() != payee.lower()):
            identity.update(verified=False, reason_code="ME_ID_PAYEE_MISMATCH")
        return identity

    def _failed(self, reason: str) -> dict:
        return {key: None for key in _PUBLIC_FIELDS} | {
            "verified": False, "reason_code": reason, "network": "me_testnet",
            "min_kyc_level": self.config.min_kyc_level, "payee": self.network.payee}

    def check(self) -> dict:
        """A fresh verification, never cached; used before any new payment step."""
        try:
            identity = self._public(self._verify())
        except Exception:  # noqa: BLE001 - cannot verify means refuse
            identity = self._failed("ME_ID_UNAVAILABLE")
        self._last = (self._monotonic(), identity)
        return identity

    def recent(self) -> dict:
        """For display only: reuse an observation up to a minute old."""
        if self._last is None or self._monotonic() - self._last[0] > _STATUS_MAX_AGE:
            return self.check()
        return self._last[1]

    def payee_mismatch(self, identity: dict) -> dict:
        return identity | {"verified": False, "reason_code": "ME_ID_PAYEE_MISMATCH"}


def payment_started(order) -> bool:
    if not isinstance(order, dict):
        return False
    settlement = order.get("settlement") or {}
    return order.get("state") in PAYMENT_STARTED_STATES or bool(
        isinstance(settlement, dict) and settlement.get("transaction_hash"))
