"""The operator page lists recent orders with the channel that placed them
(browser or MCP agent); listing never executes or pays anything."""
from __future__ import annotations

import json
import os
import stat

import httpx
import pytest
from fastapi.testclient import TestClient

from examples.monad_commerce.activity import ActivityLog
from examples.monad_commerce.public_api import create_app
from examples.monad_commerce.public_node import ApiCanaryClient

ORIGIN = 'http://127.0.0.1:8091'


class FakeCanary:
    def __init__(self):
        self.calls = []
        self.orders = {}

    def __enter__(self): return self
    def __exit__(self, *_): pass

    def request(self, method, args=None):
        self.calls.append((method, args))
        if method == 'execute':
            purchase_id = 'order-' + args['preview_id']
            self.orders.setdefault(purchase_id, {
                'purchase_id': purchase_id, 'preview_id': args['preview_id'], 'state': 'payment_submitted',
                'settlement': {'verified': False, 'status': 'pending', 'transaction_hash': '0x' + 'cc' * 32},
                'service_result': None, 'buyer_private_detail': 'never shown'})
            return self.orders[purchase_id]
        if method == 'purchase':
            if args['purchase_id'] not in self.orders:
                raise KeyError(args['purchase_id'])
            return self.orders[args['purchase_id']]
        raise AssertionError(method)


@pytest.fixture
def client(tmp_path):
    runtime = FakeCanary()
    log = ActivityLog(tmp_path / 'operator' / 'activity.json')
    app = create_app(runtime_factory=lambda: runtime, activity=log)
    with TestClient(app, base_url=ORIGIN) as http:
        http.headers['origin'] = ORIGIN
        assert http.post('/api/session', json={}).status_code == 200
        yield http, runtime, log


def test_activity_lists_orders_newest_first_with_their_channel(client):
    http, runtime, _ = client
    assert http.post('/api/execute', json={'preview_id': 'a'}).status_code == 200
    assert http.post('/api/execute', json={'preview_id': 'b'},
                     headers={'x-agentonomy-channel': 'mcp'}).status_code == 200
    runtime.orders['order-a'] = {**runtime.orders['order-a'], 'state': 'delivered',
                                 'service_result': {'rows': 2}}
    response = http.get('/api/activity')
    assert response.status_code == 200
    activities = response.json()['activities']
    assert [(a['purchase_id'], a['channel']) for a in activities] == [('order-b', 'mcp'), ('order-a', 'web')]
    assert activities[1]['purchase']['state'] == 'delivered'
    assert activities[0]['purchase']['settlement']['transaction_hash'] == '0x' + 'cc' * 32
    assert all('service_result' not in a['purchase'] and 'buyer_private_detail' not in a['purchase']
               for a in activities)
    assert all(a['recorded_at'] for a in activities)


def test_listing_activity_never_executes_a_purchase(client):
    http, runtime, _ = client
    http.post('/api/execute', json={'preview_id': 'a'}, headers={'x-agentonomy-channel': 'mcp'})
    runtime.calls.clear()
    for _ in range(3):
        assert http.get('/api/activity').status_code == 200
    assert {method for method, _ in runtime.calls} == {'purchase'}


def test_retrying_the_same_order_from_the_browser_keeps_the_original_channel(client):
    http, _, _ = client
    http.post('/api/execute', json={'preview_id': 'a'}, headers={'x-agentonomy-channel': 'mcp'})
    http.post('/api/execute', json={'preview_id': 'a'})
    activities = http.get('/api/activity').json()['activities']
    assert [(a['purchase_id'], a['channel']) for a in activities] == [('order-a', 'mcp')]


def test_unknown_channel_label_is_not_trusted_as_agent(client):
    http, _, _ = client
    http.post('/api/execute', json={'preview_id': 'a'}, headers={'x-agentonomy-channel': '<script>'})
    assert http.get('/api/activity').json()['activities'][0]['channel'] == 'web'


def test_unreadable_order_is_listed_without_a_state(client):
    http, runtime, _ = client
    http.post('/api/execute', json={'preview_id': 'a'})
    runtime.orders.clear()
    activity = http.get('/api/activity').json()['activities'][0]
    assert activity['purchase_id'] == 'order-a' and activity['purchase'] is None


def test_activity_requires_the_local_session(tmp_path):
    app = create_app(runtime_factory=FakeCanary, activity=ActivityLog(tmp_path / 'a.json'))
    with TestClient(app, base_url=ORIGIN) as http:
        assert http.get('/api/activity').status_code == 401


def test_activity_log_is_private_bounded_and_survives_restart(tmp_path):
    path = tmp_path / 'operator' / 'activity.json'
    log = ActivityLog(path, limit=3)
    for index in range(5):
        log.record(f'order-{index}', 'mcp' if index % 2 else 'web')
    log.record('order-4', 'mcp')
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    reloaded = ActivityLog(path, limit=3)
    assert [(e['purchase_id'], e['channel']) for e in reloaded.recent()] == [
        ('order-4', 'web'), ('order-3', 'mcp'), ('order-2', 'web')]
    assert set(json.loads(path.read_text())[0]) == {'purchase_id', 'channel', 'recorded_at'}


def test_mcp_node_labels_its_requests_as_mcp():
    seen = []

    def handle(request):
        seen.append(request.headers.get('x-agentonomy-channel'))
        if request.url.path == '/api/session':
            return httpx.Response(200, json={'status': 'ready'},
                                  headers={'set-cookie': 'agentonomy_monad_operator=test; HttpOnly; Path=/api'})
        return httpx.Response(200, json={'purchase_id': 'order-1', 'state': 'payment_submitted'})

    with ApiCanaryClient(transport=httpx.MockTransport(handle)) as node:
        node.execute('preview-1')
    assert seen == ['mcp', 'mcp']
