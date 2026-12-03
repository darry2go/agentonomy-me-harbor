"""Multi-service authority is opt-in and must agree across Core and the signer.

Core only allowlists the extra service resources when the signer scope lists
exactly the catalogue's extra prices; any mismatch fails startup. Without the
opt-in, Core keeps the single reconciliation resource."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from agentonomy_commerce.budget_network import NetworkConfig
from agentonomy_commerce.kms_scope import SigningScope
from examples.monad_commerce import catalog_ids
from examples.monad_commerce.catalog_ids import (
    MANDATED_RESOURCE, OUTSIDE_OFFERING_IDS, PUBLIC_OFFERING_IDS, SHOWCASE_OFFERING_IDS, SHOWCASE_SERVICES,
    core_allowed_resources,
)

ROOT = Path(__file__).resolve().parents[2]


def _scope(**changes):
    network = NetworkConfig('me_testnet', 400, ('https://rpc-a.example', 'https://rpc-b.example'),
                            '0x' + '11' * 20, '0x' + '22' * 20, '0x' + '33' * 20)
    scope = SigningScope(network, '0x' + '44' * 20, '0x' + '55' * 20, '0x' + '66' * 20, 0, 8,
                         service_amount_atomic=1000)
    return replace(scope, **changes)


def test_without_opt_in_core_keeps_the_single_resource():
    assert core_allowed_resources(_scope()) == (MANDATED_RESOURCE,)


def test_matching_signer_prices_allowlist_every_showcase_resource():
    prices = tuple(int(service['amount_atomic']) for service in SHOWCASE_SERVICES)
    resources = core_allowed_resources(_scope(extra_service_amounts_atomic=prices))
    assert resources[0] == MANDATED_RESOURCE
    assert set(resources[1:]) == {service['endpoint'] for service in SHOWCASE_SERVICES}
    assert len(resources) == 1 + len(SHOWCASE_OFFERING_IDS)


@pytest.mark.parametrize('extras', [(2000,), (2000, 3000, 4000), (2000, 3000, 5000, 8000)])
def test_mismatched_signer_prices_fail_closed(extras):
    with pytest.raises(ValueError):
        core_allowed_resources(_scope(extra_service_amounts_atomic=extras))


def test_outside_service_is_listed_but_never_allowlisted():
    prices = tuple(int(service['amount_atomic']) for service in SHOWCASE_SERVICES)
    resources = core_allowed_resources(_scope(extra_service_amounts_atomic=prices))
    assert OUTSIDE_OFFERING_IDS and set(OUTSIDE_OFFERING_IDS) <= PUBLIC_OFFERING_IDS
    for service in catalog_ids.OUTSIDE_SERVICES:
        assert service['endpoint'] not in resources
        assert int(service['amount_atomic']) not in prices


def test_core_validates_its_resource_allowlist():
    from examples.monad_commerce.public_core import validated_allowed_resources
    assert validated_allowed_resources(None) == (MANDATED_RESOURCE,)
    every = (MANDATED_RESOURCE, *(service['endpoint'] for service in SHOWCASE_SERVICES))
    assert validated_allowed_resources(every) == every
    for bad in ((), ('https://merchant.agentonomy.invalid/v1/audit',), (MANDATED_RESOURCE, MANDATED_RESOURCE),
                (MANDATED_RESOURCE, 'https://evil.example/v1/audit'), (MANDATED_RESOURCE, 7), [MANDATED_RESOURCE],
                (MANDATED_RESOURCE, *(f'https://merchant.agentonomy.invalid/v1/x{i}' for i in range(8)))):
        with pytest.raises(ValueError):
            validated_allowed_resources(bad)


def test_public_worker_derives_core_resources_from_the_signer_scope():
    source = (ROOT / 'examples/monad_commerce/public_worker.py').read_text()
    assert 'core_allowed_resources(scope)' in source and 'allowed_resources=' in source


def test_hosted_core_does_not_opt_in():
    source = (ROOT / 'examples/monad_commerce/hosted_core.py').read_text()
    assert 'allowed_resources' not in source



_SCOPE_PROBE = r"""
import json, sys
from examples.monad_commerce.catalog import ShowcaseCatalogMixin

class Core:
    def snapshot(self):
        return {'merchant_id': 'commerce_analytics', 'resource': 'r', 'allowed_resources': ['r']}

class Runtime(ShowcaseCatalogMixin):
    core = Core()
    def onboarding_status(self):
        return {'phase': sys.argv[1]}

print(json.dumps(Runtime()._mandate_scope() is not None))
"""


@pytest.mark.parametrize('phase, expected', [('ready', True), ('expired', False), ('revoked', False),
                                             ('allowance', False)])
def test_catalogue_scope_requires_a_ready_authorization(phase, expected):
    import json, os, subprocess, sys
    env = {key: value for key, value in os.environ.items() if key in {'PATH', 'HOME', 'TMPDIR', 'LANG', 'LC_ALL'}}
    env['PYTHONPATH'] = os.pathsep.join(str(ROOT / part) for part in ('apps/marketplace', '.', 'apps/core'))
    completed = subprocess.run([sys.executable, '-c', _SCOPE_PROBE, phase], cwd=ROOT, env=env,
                               capture_output=True, text=True, check=True)
    assert json.loads(completed.stdout) is expected
