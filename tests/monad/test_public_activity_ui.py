"""The page shows recent orders placed by the browser or an MCP agent, refreshes
them without paying, and opens an agent's order in the order panel; no network."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2] / "examples/monad_commerce/public_web"
UI_SOURCE = ROOT / "app.js"

PROGRAM = r'''
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const SEARCH = process.argv[2];
const SETTLED_ATOMIC = process.argv[3];
const EMPTY = process.argv[4] === 'empty';
const OWNER = '0x1111111111111111111111111111111111111111';
const TOKEN = '0x2222222222222222222222222222222222222222';
const MCP_HASH = '0x' + 'aa'.repeat(32);
const WEB_HASH = '0x' + 'bb'.repeat(32);
const ids = ['message', 'purchase-id', 'purchase-status', 'result', 'tx-links', 'commerce', 'execute',
  'service-price', 'activity-list', 'activity-empty', 'activity-refresh'];
const element = (tag, id) => ({tag, id, value: '', textContent: '', href: '', className: '', disabled: false,
  style: {}, dataset: {}, children: [], replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }});
const nodes = Object.fromEntries(ids.map(id => [id, element('div', id)]));
const status = {owner: OWNER, chain_id: 400, token: TOKEN, executor: '0x' + '33'.repeat(20),
  execution_signer: OWNER, payee: '0x' + '44'.repeat(20), mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.001'}, onboarding: {phase: 'ready'}, commerce: null};
const activities = EMPTY ? [] : [
  {purchase_id: 'order-mcp', channel: 'mcp', recorded_at: '2026-12-01T10:00:02Z',
   purchase: {purchase_id: 'order-mcp', state: 'delivered', settlement: {transaction_hash: MCP_HASH,
     status: 'verified', verified: true, chain_id: 400, receipt_status: 1, two_rpc_verified: true,
     amount_atomic: SETTLED_ATOMIC, token: TOKEN}}},
  {purchase_id: 'order-web', channel: 'web', recorded_at: '2026-12-01T10:00:01Z',
   purchase: {purchase_id: 'order-web', state: 'payment_submitted',
     settlement: {verified: false, status: 'pending', transaction_hash: WEB_HASH}}},
  {purchase_id: 'order-gone', channel: 'web', recorded_at: '2026-12-01T10:00:00Z', purchase: null}];
const calls = [];
async function fetch(path, options = {}) {
  calls.push((options.method || 'GET') + ' ' + path);
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') return reply(status);
  if (path === '/api/activity') return reply({activities});
  if (path === '/api/purchases/order-mcp') return reply({purchase_id: 'order-mcp', state: 'delivered',
    settlement: activities[0].purchase.settlement, service_result: {rows: 2}});
  throw new Error('unexpected fetch ' + path);
}
const intervals = [];
function setInterval(fn, ms) { intervals.push({fn, ms}); return intervals.length; }
function clearInterval() {}
const document = {readyState: 'complete', title: '', documentElement: {lang: ''},
  getElementById(id) { return nodes[id]; }, querySelectorAll() { return []; },
  createElement(tag) { return element(tag); }, addEventListener() {}};
const settle = async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); };
function describe(row) {
  const part = name => (row.children.find(c => c.className === name) || {}).textContent;
  const link = row.children.find(c => c.tag === 'a');
  return {channel: part('activity-channel'), state: part('activity-state'), payment: part('activity-payment'),
          order: part('activity-open'), link: link ? link.href : null};
}
async function main() {
  const context = {console, document, fetch, TextEncoder, setInterval, clearInterval,
                   crypto: {randomUUID: () => 'id-1'}, window: {}, location: {search: SEARCH}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await settle();
  const rows = nodes['activity-list'].children.map(describe);
  const empty = nodes['activity-empty'].textContent;
  const polling = intervals.map(i => i.ms);
  const before = calls.filter(c => c === 'GET /api/activity').length;
  if (intervals.length) { await intervals[0].fn(); await settle(); }
  const refreshed = calls.filter(c => c === 'GET /api/activity').length - before;
  let opened = null;
  if (!EMPTY) {
    const openButton = nodes['activity-list'].children[0].children.find(c => c.className === 'activity-open');
    await openButton.onclick();
    await settle();
    opened = {input: nodes['purchase-id'].value, status: nodes['purchase-status'].textContent,
              result: nodes['result'].textContent};
  }
  process.stdout.write(JSON.stringify({rows, empty, polling, refreshed, opened,
    paid: calls.filter(c => c.includes('/api/execute') || c.includes('/recover')).length}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''


def _run(search: str = "", settled_atomic: str = "1000", mode: str = "full") -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), search, settled_atomic, mode],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_has_an_activity_panel():
    html = (ROOT / "index.html").read_text()
    for marker in ('id="activity-list"', 'id="activity-empty"', 'id="activity-refresh"',
                   'data-i18n="activity_heading"'):
        assert marker in html


def test_recent_orders_show_channel_state_and_payment():
    result = _run()
    mcp, web, gone = result["rows"]
    assert mcp["channel"] == "Agent · MCP" and mcp["state"] == "delivered"
    assert "0.001 TestUSD" in mcp["payment"] and "verified" in mcp["payment"].lower()
    assert mcp["link"].endswith("aa" * 32) and mcp["order"] == "order-mcp"
    assert web["channel"] == "Browser" and web["state"] == "payment_submitted"
    assert "verified" not in web["payment"].lower() and web["link"].endswith("bb" * 32)
    assert gone["link"] is None and gone["state"] and gone["order"] == "order-gone"
    assert result["empty"] == ""


def test_chinese_channel_labels():
    mcp, web, _ = _run("?lang=zh")["rows"]
    assert mcp["channel"] == "智能体 · MCP" and web["channel"] == "浏览器"
    assert "已复验" in mcp["payment"]


def test_a_settlement_for_another_amount_is_not_shown_as_verified():
    mcp = _run(settled_atomic="300000")["rows"][0]
    assert "verified" not in mcp["payment"].lower()


def test_activity_refreshes_on_a_timer_without_paying():
    result = _run()
    assert result["polling"] and result["polling"][0] >= 5000
    assert result["refreshed"] == 1
    assert result["paid"] == 0


def test_opening_an_agent_order_queries_it_in_the_order_panel():
    opened = _run()["opened"]
    assert opened["input"] == "order-mcp" and opened["status"] == "delivered"
    assert '"rows": 2' in opened["result"]


def test_empty_activity_shows_a_hint():
    result = _run(mode="empty")
    assert result["rows"] == [] and result["empty"] == "No orders yet. Orders placed here or by an MCP agent appear in this list."
