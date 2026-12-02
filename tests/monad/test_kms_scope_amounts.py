"""The KMS signing scope can allow a small, explicit set of service prices.

Without ``extra_service_amounts_atomic`` the scope and its JSON form behave
exactly as before (one fixed price). With it, the signer signs only the listed
prices; every other amount is refused before KMS is called."""
from dataclasses import replace

import pytest

from agentonomy_commerce.kms_scope import SigningScope
from apps.facilitator.budget_protocol import PurchaseExecution

from test_kms_scope import setup_scope  # noqa: F401  (pytest fixture)


def _scope_json(scope, **extra):
    network = scope.network
    value = {
        'network': {'mode': network.mode, 'chain_id': network.chain_id, 'rpc_urls': list(network.rpc_urls),
                    'token': network.token, 'executor': network.executor, 'payee': network.payee},
        'owner': scope.owner, 'execution_address': scope.execution_address,
        'relayer_address': scope.relayer_address, 'nonce_min': scope.nonce_min, 'nonce_max': scope.nonce_max,
        'service_amount_atomic': 300000,
    }
    return value | extra


def _with_amount(s, amount):
    return replace(s.purchase, amount=amount)


def test_default_scope_allows_only_the_fixed_price(setup_scope):
    s = setup_scope
    assert s.scope.allowed_service_amounts_atomic == frozenset({300000})
    with pytest.raises(ValueError):
        s.signer.sign_execution(s.grant, s.signature, _with_amount(s, 2000))
    assert s.execution.calls == []


def test_extra_prices_are_signed_and_others_refused_without_kms(setup_scope):
    s = setup_scope
    s.signer.scope = replace(s.scope, extra_service_amounts_atomic=(2000, 3000, 5000))
    for amount in (300000, 2000, 3000, 5000):
        s.signer.sign_execution(s.grant, s.signature, _with_amount(s, amount))
    assert len(s.execution.calls) == 4
    for amount in (1000, 4000, 300001, 500001):
        with pytest.raises(ValueError):
            s.signer.sign_execution(s.grant, s.signature, _with_amount(s, amount))
    assert len(s.execution.calls) == 4


@pytest.mark.parametrize('extras', [
    (0,), (500001,), (300000,), (2000, 2000), tuple(range(1000, 10000, 1000)), (True,), ('2000',),
])
def test_extra_prices_must_be_small_distinct_bounded_integers(setup_scope, extras):
    with pytest.raises(ValueError):
        replace(setup_scope.scope, extra_service_amounts_atomic=extras)


def test_json_round_trip_keeps_old_shape_and_accepts_the_new_key(setup_scope):
    s = setup_scope
    old = SigningScope.from_json(_scope_json(s.scope))
    assert old.extra_service_amounts_atomic == ()
    new = SigningScope.from_json(_scope_json(s.scope, extra_service_amounts_atomic=[5000, 2000, 3000]))
    assert new.extra_service_amounts_atomic == (2000, 3000, 5000)
    assert new.allowed_service_amounts_atomic == frozenset({300000, 2000, 3000, 5000})
    with pytest.raises(ValueError):
        SigningScope.from_json(_scope_json(s.scope, extra_service_amounts_atomic=[2000], unexpected=1))


def test_extra_price_still_cannot_exceed_the_grant_per_payment_limit(setup_scope):
    s = setup_scope
    grant = replace(s.grant, max_per_payment=2500)
    s.signer.scope = replace(s.scope, extra_service_amounts_atomic=(3000,))
    from apps.facilitator.budget_protocol import hash_grant, sign_grant
    signature = sign_grant(grant, s.owner.key, 10143, s.network.executor)
    execution = PurchaseExecution('0x' + hash_grant(grant, 10143, s.network.executor).hex(),
                                  s.purchase.purchase_id, s.purchase.quote_hash, 3000, s.purchase.deadline)
    with pytest.raises(ValueError):
        s.signer.sign_execution(grant, signature, execution)
    assert s.execution.calls == []
