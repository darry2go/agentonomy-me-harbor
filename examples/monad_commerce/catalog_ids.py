"""Offering IDs the local operator API and MCP node may quote.

Kept dependency-free so the API and node can validate input without importing
the Marketplace. Listing an ID never authorizes payment; Core decides that.
"""
MANDATED_OFFERING_ID = 'csv-reconciliation-v1'
SHOWCASE_OFFERING_IDS = ('cashflow-summary-v1', 'anomaly-audit-v1', 'category-insights-v1')
PUBLIC_OFFERING_IDS = frozenset((MANDATED_OFFERING_ID, *SHOWCASE_OFFERING_IDS))
