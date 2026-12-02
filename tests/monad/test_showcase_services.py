"""Deterministic results of the three showcase services over transaction CSV.

Same validation as the reconciliation report (exact duplicates counted once,
conflicting IDs and mixed currencies rejected); results use exact decimals."""
from __future__ import annotations

import pytest

from examples.monad_commerce.showcase_services import (
    SERVICE_FUNCTIONS, anomaly_audit, cashflow_summary, category_insights,
)
from examples.monad_commerce.catalog_ids import SHOWCASE_SERVICES

CSV = """transaction_id,date,description,amount,currency,category
1,2026-10-03,Client invoice,1200.00,usd,sales
2,2026-10-05,Cloud hosting,-80.00,USD,software
3,2026-10-05,Cloud hosting,-80.00,USD,software
4,2026-10-12,Office rent,-900.00,USD,rent
5,2026-11-02,Client invoice,1500.00,USD,sales
6,2026-11-04,Team lunch,-45.50,USD,meals
7,2026-11-20,Cloud hosting,-80.00,USD,software
7,2026-11-20,Cloud hosting,-80.00,USD,software
8,2026-11-21,Laptop,-2400.00,USD,equipment
"""


def test_every_showcase_service_has_a_function():
    assert set(SERVICE_FUNCTIONS) == {service['path'] for service in SHOWCASE_SERVICES}


def test_cashflow_summary_by_month():
    result = cashflow_summary(CSV)
    assert result['currency'] == 'USD'
    assert result['months'] == [
        {'month': '2026-10', 'income': '1200.00', 'expense': '1060.00', 'net': '140.00', 'transactions': 4},
        {'month': '2026-11', 'income': '1500.00', 'expense': '2525.50', 'net': '-1025.50', 'transactions': 4},
    ]
    assert result['totals'] == {'income': '2700.00', 'expense': '3585.50', 'net': '-885.50'}
    assert result['unique_transaction_count'] == 8


def test_anomaly_audit_flags_duplicates_double_charges_and_outliers():
    result = anomaly_audit(CSV)
    assert result['exact_duplicate_ids'] == ['7']
    assert result['possible_double_charges'] == [
        {'date': '2026-10-05', 'description': 'Cloud hosting', 'amount': '-80.00', 'transaction_ids': ['2', '3']},
    ]
    assert [item['transaction_id'] for item in result['large_amounts']] == ['8']
    assert result['large_amounts'][0]['amount'] == '-2400.00'
    assert result['checked_transactions'] == 8


def test_category_insights_rank_expense_share():
    result = category_insights(CSV)
    assert result['total_expense'] == '3585.50'
    assert result['categories'] == [
        {'category': 'equipment', 'expense': '2400.00', 'share_percent': '66.94', 'transactions': 1},
        {'category': 'rent', 'expense': '900.00', 'share_percent': '25.10', 'transactions': 1},
        {'category': 'software', 'expense': '240.00', 'share_percent': '6.69', 'transactions': 3},
        {'category': 'meals', 'expense': '45.50', 'share_percent': '1.27', 'transactions': 1},
    ]


def test_income_only_file_has_no_expense_categories():
    csv = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales\n'
    assert category_insights(csv) == {'currency': 'USD', 'total_expense': '0.00', 'categories': []}
    assert anomaly_audit(csv)['large_amounts'] == []


@pytest.mark.parametrize('bad', [
    'nope',
    'transaction_id,date,description,amount,currency,category\n1,2026-10-03,A,1.00,USD,x\n1,2026-10-03,B,1.00,USD,x\n',
    'transaction_id,date,description,amount,currency,category\n1,2026-10-03,A,1.00,USD,x\n2,2026-10-03,B,1.00,EUR,x\n',
])
def test_invalid_input_is_rejected_by_every_service(bad):
    for function in SERVICE_FUNCTIONS.values():
        with pytest.raises(ValueError):
            function(bad)
