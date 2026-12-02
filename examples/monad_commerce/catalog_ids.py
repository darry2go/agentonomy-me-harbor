"""Service list the local operator API, MCP node and Core composition share.

Kept dependency-free so the API, node and Core worker can validate input
without importing the Marketplace. Listing a service never authorizes payment:
Core allowlists resources and the KMS signer allowlists prices, and both must
agree (see ``core_allowed_resources``).
"""
MANDATED_OFFERING_ID = 'csv-reconciliation-v1'
MERCHANT_BASE = 'https://merchant.agentonomy.invalid/v1'
MANDATED_RESOURCE = MERCHANT_BASE + '/reconcile'

# Extra first-party services over the same transaction CSV. Prices are TestUSD
# atomic units (6 decimals). They become payable only when the deployment's
# signer scope lists exactly these prices.
SHOWCASE_SERVICES = (
    {
        'offering_id': 'cashflow-summary-v1',
        'name': 'Monthly cash-flow summary',
        'description': 'Summarise income, expense and net cash flow per month from transaction CSV. '
                       'No financial advice.',
        'path': 'cashflow',
        'amount_atomic': '2000',
        'tags': ['csv', 'cashflow', 'summary', 'commerce'],
    },
    {
        'offering_id': 'anomaly-audit-v1',
        'name': 'Duplicate and anomaly audit',
        'description': 'Flag repeated transactions, possible double charges and unusually large amounts '
                       'in transaction CSV.',
        'path': 'audit',
        'amount_atomic': '3000',
        'tags': ['csv', 'audit', 'anomaly', 'commerce'],
    },
    {
        'offering_id': 'category-insights-v1',
        'name': 'Category spend insights',
        'description': 'Rank spending categories and their share of total expense from transaction CSV.',
        'path': 'insights',
        'amount_atomic': '5000',
        'tags': ['csv', 'category', 'insights', 'commerce'],
    },
)

# Listed for comparison only: never allowlisted by Core and never priced in
# the signer scope, so the page and MCP can show a refusal with no payment.
OUTSIDE_SERVICES = (
    {
        'offering_id': 'cashflow-forecast-v1',
        'name': 'Cash-flow forecast',
        'description': 'Project the next quarter of cash flow from transaction CSV. Not covered by the '
                       "owner's Core allowlist, so Core refuses payment.",
        'path': 'forecast',
        'amount_atomic': '8000',
        'tags': ['csv', 'forecast', 'commerce'],
    },
)

for _service in (*SHOWCASE_SERVICES, *OUTSIDE_SERVICES):
    _service['endpoint'] = MERCHANT_BASE + '/' + _service['path']
del _service

SHOWCASE_OFFERING_IDS = tuple(service['offering_id'] for service in SHOWCASE_SERVICES)
OUTSIDE_OFFERING_IDS = tuple(service['offering_id'] for service in OUTSIDE_SERVICES)
PUBLIC_OFFERING_IDS = frozenset((MANDATED_OFFERING_ID, *SHOWCASE_OFFERING_IDS, *OUTSIDE_OFFERING_IDS))
SHOWCASE_PRICES_ATOMIC = frozenset(int(service['amount_atomic']) for service in SHOWCASE_SERVICES)


def core_allowed_resources(scope):
    """Core's resource allowlist for a validated signer scope.

    Opt-in: a scope without extra prices keeps the single reconciliation
    resource. A scope with extra prices must list exactly the showcase prices,
    otherwise startup fails rather than leaving Core and the signer disagreeing.
    """
    extras = frozenset(scope.extra_service_amounts_atomic)
    if not extras:
        return (MANDATED_RESOURCE,)
    if extras != SHOWCASE_PRICES_ATOMIC or scope.service_amount_atomic in extras:
        raise ValueError('signer extra prices must match the showcase catalogue exactly')
    return (MANDATED_RESOURCE, *(service['endpoint'] for service in SHOWCASE_SERVICES))
