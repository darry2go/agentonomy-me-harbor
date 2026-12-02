"""Deterministic showcase services over the reconciliation CSV format.

Every function first runs the reconciliation validator, so input rules match
the paid report exactly: one currency, exact duplicate rows counted once and
conflicting transaction IDs rejected. Money uses exact two-decimal Decimals.
No financial advice; results are descriptive only.
"""
from __future__ import annotations

import csv
from decimal import ROUND_HALF_UP, Decimal
import io
from typing import Any

from agentonomy_commerce.merchant import _CSV_COLUMNS, _format_money, _normalize_row, reconcile_csv

_ZERO = Decimal('0.00')
_OUTLIER_FACTOR = Decimal(3)


def _unique_rows(csv_text: str) -> tuple[dict[str, Any], list[dict[str, str]]]:
    report = reconcile_csv(csv_text)  # raises ValueError on any invalid input
    reader = csv.reader(io.StringIO(csv_text, newline=''), strict=True)
    header = [item.strip() for item in next(reader)]
    header[0] = header[0].lstrip('﻿')
    indexes = {name: header.index(name) for name in _CSV_COLUMNS}
    rows: dict[str, dict[str, str]] = {}
    for row_number, values in enumerate(reader, start=2):
        if not values or all(not value.strip() for value in values):
            continue
        row = _normalize_row({name: values[indexes[name]] for name in _CSV_COLUMNS}, row_number)
        rows.setdefault(row['transaction_id'], row)
    return report, list(rows.values())


def _currency(rows: list[dict[str, str]]) -> str | None:
    return rows[0]['currency'] if rows else None


def cashflow_summary(csv_text: str) -> dict[str, Any]:
    report, rows = _unique_rows(csv_text)
    months: dict[str, dict[str, Any]] = {}
    for row in rows:
        amount = Decimal(row['amount'])
        month = months.setdefault(row['date'][:7], {'income': _ZERO, 'expense': _ZERO, 'transactions': 0})
        month['income' if amount > 0 else 'expense'] += abs(amount)
        month['transactions'] += 1
    income = sum((month['income'] for month in months.values()), _ZERO)
    expense = sum((month['expense'] for month in months.values()), _ZERO)
    return {
        'currency': _currency(rows),
        'months': [
            {'month': key, 'income': _format_money(value['income']), 'expense': _format_money(value['expense']),
             'net': _format_money(value['income'] - value['expense']), 'transactions': value['transactions']}
            for key, value in sorted(months.items())
        ],
        'totals': {'income': _format_money(income), 'expense': _format_money(expense),
                   'net': _format_money(income - expense)},
        'unique_transaction_count': report['unique_transaction_count'],
    }


def anomaly_audit(csv_text: str) -> dict[str, Any]:
    report, rows = _unique_rows(csv_text)
    groups: dict[tuple[str, str, str], list[str]] = {}
    for row in rows:
        groups.setdefault((row['date'], row['description'].casefold(), row['amount']), []).append(row)
    double_charges = [
        {'date': members[0]['date'], 'description': members[0]['description'], 'amount': members[0]['amount'],
         'transaction_ids': [member['transaction_id'] for member in members]}
        for members in groups.values() if len(members) > 1
    ]
    expenses = [(row, -Decimal(row['amount'])) for row in rows if Decimal(row['amount']) < 0]
    large = []
    if len(expenses) >= 3:
        total = sum((value for _, value in expenses), _ZERO)
        for row, value in expenses:
            others_average = (total - value) / (len(expenses) - 1)
            if value >= others_average * _OUTLIER_FACTOR:
                large.append({'transaction_id': row['transaction_id'], 'date': row['date'],
                              'description': row['description'], 'amount': row['amount'],
                              'others_average': _format_money(others_average.quantize(_ZERO, ROUND_HALF_UP))})
    return {
        'currency': _currency(rows),
        'exact_duplicate_ids': report['duplicate_ids'],
        'possible_double_charges': double_charges,
        'large_amounts': large,
        'rule': 'large = expense at least 3x the average of the other expenses; '
                'double charge = same date, description and amount under different IDs',
        'checked_transactions': len(rows),
    }


def category_insights(csv_text: str) -> dict[str, Any]:
    _, rows = _unique_rows(csv_text)
    categories: dict[str, dict[str, Any]] = {}
    for row in rows:
        amount = Decimal(row['amount'])
        if amount >= 0:
            continue
        entry = categories.setdefault(row['category'], {'expense': _ZERO, 'transactions': 0})
        entry['expense'] -= amount
        entry['transactions'] += 1
    total = sum((entry['expense'] for entry in categories.values()), _ZERO)
    ranked = sorted(categories.items(), key=lambda item: (-item[1]['expense'], item[0]))
    return {
        'currency': _currency(rows),
        'total_expense': _format_money(total),
        'categories': [
            {'category': name, 'expense': _format_money(entry['expense']),
             'share_percent': str((entry['expense'] * 100 / total).quantize(_ZERO, ROUND_HALF_UP)),
             'transactions': entry['transactions']}
            for name, entry in ranked
        ],
    }


# Keyed by the merchant path in ``catalog_ids.SHOWCASE_SERVICES``.
SERVICE_FUNCTIONS = {
    'cashflow': cashflow_summary,
    'audit': anomaly_audit,
    'insights': category_insights,
}
