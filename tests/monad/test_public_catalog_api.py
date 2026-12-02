"""The operator API and MCP node can quote any listed public service; anything
else is rejected before reaching the runtime. Payment authority stays in Core."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from examples.monad_commerce.activity import ActivityLog
from examples.monad_commerce.public_api import create_app
from examples.monad_commerce.public_node import ApiCanaryClient

ORIGIN = 'http://127.0.0.1:8091'
CSV = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales'


class FakeCanary:
    def __init__(self):
        self.calls = []

    def __enter__(self): return self
    def __exit__(self, *_): pass

    def request(self, method, args=None):
        self.calls.append((method, args))
        if method == 'preview':
            return {'preview_id': 'preview-' + args['offering_id'], 'offering_id': args['offering_id']}
        if method == 'execute':
            return {'purchase_id': 'order-1', 'offering_id': 'anomaly-audit-v1',
                    'state': 'confirmation_required', 'reason_code': 'RISK_PROVIDER_DENIED'}
        if method == 'purchase':
            return {'purchase_id': 'order-1', 'offering_id': 'anomaly-audit-v1',
                    'state': 'confirmation_required', 'reason_code': 'RISK_PROVIDER_DENIED'}
        raise AssertionError(method)


@pytest.fixture
def client(tmp_path):
    runtime = FakeCanary()
    app = create_app(runtime_factory=lambda: runtime, activity=ActivityLog(tmp_path / 'a.json'))
    with TestClient(app, base_url=ORIGIN) as http:
        http.headers['origin'] = ORIGIN
        assert http.post('/api/session', json={}).status_code == 200
        yield http, runtime


def test_preview_defaults_to_the_reconciliation_report(client):
    http, runtime = client
    assert http.post('/api/preview', json={'csv_text': CSV, 'idempotency_key': 'k1'}).status_code == 200
    assert runtime.calls[-1][1]['offering_id'] == 'csv-reconciliation-v1'


def test_preview_accepts_a_listed_showcase_service(client):
    http, runtime = client
    response = http.post('/api/preview', json={'offering_id': 'anomaly-audit-v1', 'csv_text': CSV,
                                               'idempotency_key': 'k2'})
    assert response.status_code == 200 and response.json()['offering_id'] == 'anomaly-audit-v1'


def test_preview_rejects_an_unlisted_service_before_the_runtime(client):
    http, runtime = client
    response = http.post('/api/preview', json={'offering_id': 'anything-else', 'csv_text': CSV,
                                               'idempotency_key': 'k3'})
    assert response.status_code == 422 and not runtime.calls


def test_activity_shows_why_core_refused(client):
    http, _ = client
    http.post('/api/execute', json={'preview_id': 'preview-anomaly-audit-v1'}, headers={'x-agentonomy-channel': 'mcp'})
    purchase = http.get('/api/activity').json()['activities'][0]['purchase']
    assert purchase['reason_code'] == 'RISK_PROVIDER_DENIED' and purchase['offering_id'] == 'anomaly-audit-v1'


def test_mcp_node_can_quote_listed_services_only():
    sent = []

    def handle(request):
        if request.url.path == '/api/session':
            return httpx.Response(200, json={'status': 'ready'},
                                  headers={'set-cookie': 'agentonomy_monad_operator=test; HttpOnly; Path=/api'})
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={'preview_id': 'p'})

    with ApiCanaryClient(transport=httpx.MockTransport(handle)) as node:
        node.request('preview', {'offering_id': 'cashflow-summary-v1', 'csv_text': CSV, 'idempotency_key': 'k'})
        with pytest.raises(ValueError):
            node.request('preview', {'offering_id': 'unknown-v1', 'csv_text': CSV, 'idempotency_key': 'k'})
    assert sent == [{'offering_id': 'cashflow-summary-v1', 'csv_text': CSV, 'idempotency_key': 'k'}]


def test_public_mcp_tool_descriptions_match_the_catalogue():
    import asyncio
    from examples.monad_commerce.public_node import PublicMarketplaceClient
    tools = {tool.name: tool.description for tool in asyncio.run(PublicMarketplaceClient(None).list_tools())}
    assert "0.30" not in " ".join(tools.values())
    assert "several" in tools["search_clink_services"] and "within_mandate" in tools["search_clink_services"]
    assert "quoted price" in tools["create_clink_purchase_preview"]
    assert "public testnet" in tools["execute_clink_purchase"]
