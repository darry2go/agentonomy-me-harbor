"""The page lists every service with whether Core allows paying for it, lets
the operator try an outside service to show Core refusing it, and explains the
refusal in the activity list and the pipeline. No wallet request; no network."""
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
const OWNER = '0x1111111111111111111111111111111111111111';
const TOKEN = '0x2222222222222222222222222222222222222222';
const ids = ['message', 'purchase-id', 'purchase-status', 'result', 'tx-links', 'commerce', 'execute', 'preview',
  'service-price', 'csv', 'activity-list', 'activity-empty', 'catalog-list', 'flow-caption', 'flow-policy',
  'flow-agent', 'flow-kms'];
const element = (tag, id) => ({tag, id, value: '', textContent: '', href: '', className: '', disabled: false,
  style: {}, dataset: {}, children: [], replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }});
const nodes = Object.fromEntries(ids.map(id => [id, element('div', id)]));
nodes['csv'].value = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales';
const status = {owner: OWNER, chain_id: 400, token: TOKEN, executor: '0x' + '33'.repeat(20),
  execution_signer: OWNER, payee: '0x' + '44'.repeat(20), mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.001'}, onboarding: {phase: 'ready'}, commerce: null};
const services = {items: [
  {offering_id: 'anomaly-audit-v1', name: 'Duplicate and anomaly audit', description: 'Flag duplicates.',
   price_usd: '0.003', within_mandate: false},
  {offering_id: 'csv-reconciliation-v1', name: 'CSV expense reconciliation', description: 'Reconcile CSV.',
   price_usd: '0.001', within_mandate: true}]};
const denied = {purchase_id: 'order-denied', offering_id: 'anomaly-audit-v1', state: 'confirmation_required',
  reason_code: 'RISK_PROVIDER_DENIED'};
let activities = [];
const calls = [];
async function fetch(path, options = {}) {
  calls.push([options.method || 'GET', path, options.body ? JSON.parse(options.body) : null]);
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') return reply(status);
  if (path.startsWith('/api/services')) return reply(services);
  if (path === '/api/activity') return reply({activities});
  if (path === '/api/preview') return reply({preview_id: 'preview-denied', offering_id: 'anomaly-audit-v1'});
  if (path === '/api/execute') {
    activities = [{purchase_id: 'order-denied', channel: 'web', recorded_at: '2026-12-01T10:00:00Z', purchase: denied}];
    return reply(denied);
  }
  throw new Error('unexpected fetch ' + path);
}
const walletCalls = [];
const provider = {on() {}, async request({method}) { walletCalls.push(method); throw new Error('no wallet use'); }};
const document = {readyState: 'complete', title: '', documentElement: {lang: ''},
  getElementById(id) { return nodes[id]; }, querySelectorAll() { return []; },
  createElement(tag) { return element(tag); }, addEventListener() {}};
const settle = async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); };
const describe = card => Object.fromEntries(card.children.filter(c => c.className).map(c =>
  [c.className, {text: c.textContent, disabled: c.disabled, scope: c.dataset.scope}]));
async function main() {
  const context = {console, document, fetch, TextEncoder, crypto: {randomUUID: () => 'id-1'},
                   window: {okxwallet: provider}, location: {search: SEARCH}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await settle();
  const cards = nodes['catalog-list'].children.map(describe);
  const outside = nodes['catalog-list'].children[1].children.find(c => c.className === 'catalog-action');
  await outside.onclick();
  await settle();
  const row = nodes['activity-list'].children[0];
  const part = name => (row.children.find(c => c.className === name) || {}).textContent;
  process.stdout.write(JSON.stringify({cards, message: nodes['message'].textContent,
    calls: calls.filter(c => c[0] === 'POST' && c[1] !== '/api/session').map(c => [c[1], c[2]]),
    activity: {service: part('activity-service'), state: part('activity-state'), payment: part('activity-payment')},
    flow: {agent: nodes['flow-agent'].dataset.state, policy: nodes['flow-policy'].dataset.state,
           kms: nodes['flow-kms'].dataset.state, caption: nodes['flow-caption'].textContent},
    previewId: ui.state().preview_id, walletCalls}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''


def _run(search: str = "") -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), search],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_has_a_catalog():
    html = (ROOT / "index.html").read_text()
    assert 'id="catalog-list"' in html and 'data-i18n="catalog_heading"' in html


def test_catalog_lists_mandated_services_first_and_marks_scope():
    inside, outside = _run()["cards"]
    assert inside["catalog-name"]["text"] == "CSV expense reconciliation"
    assert inside["catalog-price"]["text"] == "0.001 TestUSD"
    assert inside["catalog-scope"] == {"text": "Payable under your mandate", "disabled": False, "scope": "within"}
    assert outside["catalog-scope"] == {"text": "Not allowed by Core · refused", "disabled": False, "scope": "outside"}
    assert outside["catalog-action"]["text"] == "Try to buy" and outside["catalog-action"]["disabled"] is False
    assert "catalog-action" not in inside and inside["catalog-buy"]["text"] == "Buy this service"


def test_trying_an_outside_service_shows_core_refusing_it_without_paying():
    result = _run()
    assert result["calls"][0][0] == "/api/preview"
    assert result["calls"][0][1]["offering_id"] == "anomaly-audit-v1"
    assert result["calls"][1] == ["/api/execute", {"preview_id": "preview-denied"}]
    assert len(result["calls"]) == 2
    assert "Core" in result["message"] and "mandate" in result["message"] and "Nothing was paid" in result["message"]
    assert result["previewId"] is None, "the main purchase panel keeps its own quote"
    assert result["walletCalls"] == []


def test_refusal_is_explained_in_activity_and_pipeline():
    result = _run()
    assert result["activity"]["service"] == "Duplicate and anomaly audit"
    assert result["activity"]["state"] == "Refused by Core"
    assert result["activity"]["payment"] == "Nothing paid"
    flow = result["flow"]
    assert flow["agent"] == "done" and flow["policy"] == "stopped" and flow["kms"] == "idle"
    assert "mandate" in flow["caption"]


def test_chinese_catalog_labels():
    result = _run("?lang=zh")
    inside, outside = result["cards"]
    assert inside["catalog-scope"]["text"] == "在授权内，可支付"
    assert outside["catalog-action"]["text"] == "尝试购买"
    assert result["activity"]["state"] == "Core 已拒绝"


def test_an_empty_catalogue_is_retried_on_the_refresh_timer():
    program = PROGRAM.replace("if (path.startsWith('/api/services')) return reply(services);",
      "if (path.startsWith('/api/services')) { servicesCalls += 1; if (servicesCalls === 1) throw new Error('cold'); return reply(services); }")
    program = program.replace("const calls = [];", "const calls = []; let servicesCalls = 0; const intervals = [];")
    program = program.replace("const context = {console, document, fetch,",
      "const context = {setInterval(fn, ms) { intervals.push(fn); return 1; }, clearInterval() {}, console, document, fetch,")
    program = program.replace("  const cards = nodes['catalog-list'].children.map(describe);",
      "  const empty = nodes['catalog-list'].children.length === 1 && !nodes['catalog-list'].children[0].children.length;\n"
      "  await intervals[0](); await settle();\n"
      "  process.stdout.write(JSON.stringify({empty, after: nodes['catalog-list'].children.length})); return;\n"
      "  const cards = nodes['catalog-list'].children.map(describe);")
    completed = subprocess.run(["node", "-e", program, str(UI_SOURCE), ""], check=True, capture_output=True, text=True)
    assert json.loads(completed.stdout) == {"empty": True, "after": 2}


def test_catalogue_is_refreshed_when_the_authorization_becomes_ready():
    program = PROGRAM.replace("onboarding: {phase: 'ready'}", "onboarding: {phase: 'allowance'}")
    program = program.replace("if (path.startsWith('/api/services')) return reply(services);",
      "if (path.startsWith('/api/services')) { const ready = status.onboarding.phase === 'ready';"
      " return reply({items: services.items.map(i => ({...i, within_mandate: ready && i.within_mandate}))}); }")
    program = program.replace("const provider = {on() {}, async request({method}) { walletCalls.push(method); throw new Error('no wallet use'); }};",
      "const provider = {on() {}, async request({method}) { walletCalls.push(method);"
      " if (method === 'eth_requestAccounts' || method === 'eth_accounts') return [OWNER];"
      " if (method === 'eth_chainId') return '0x190'; throw new Error('unexpected'); }};")
    program = program.replace("  const cards = nodes['catalog-list'].children.map(describe);",
      "  const before = nodes['catalog-list'].children.map(describe).map(c => c['catalog-scope'].scope);\n"
      "  status.onboarding.phase = 'ready';\n"
      "  await ui.connect(); await settle();\n"
      "  const after = nodes['catalog-list'].children.map(describe).map(c => c['catalog-scope'].scope);\n"
      "  process.stdout.write(JSON.stringify({before, after})); return;\n"
      "  const cards = nodes['catalog-list'].children.map(describe);")
    completed = subprocess.run(["node", "-e", program, str(UI_SOURCE), ""], check=True, capture_output=True, text=True)
    assert json.loads(completed.stdout) == {"before": ["outside", "outside"], "after": ["within", "outside"]}


def test_activity_verifies_each_order_at_its_own_service_price():
    settled = ("{transaction_hash: '0x' + h.repeat(32), status: 'verified', verified: true, chain_id: 400,"
               " receipt_status: 1, two_rpc_verified: true, amount_atomic: a, token: TOKEN}")
    program = PROGRAM.replace("'flow-agent', 'flow-kms'];", "'flow-agent', 'flow-kms', 'metric-spent'];")
    program = program.replace("let activities = [];",
      f"const paid = (id, offering, a, h) => ({{purchase_id: id, channel: 'mcp', recorded_at: '2026-12-03T02:39:00Z',"
      f" purchase: {{purchase_id: id, offering_id: offering, state: 'delivered', settlement: {settled}}}}});\n"
      "let activities = [paid('o2', 'anomaly-audit-v1', '3000', 'bb'), paid('o1', 'csv-reconciliation-v1', '1000', 'aa'),"
      " paid('o3', 'anomaly-audit-v1', '1000', 'cc')];")
    program = program.replace("  const cards = nodes['catalog-list'].children.map(describe);",
      "  const rows = nodes['activity-list'].children.map(r => (r.children.find(c => c.className === 'activity-payment') || {}).textContent);\n"
      "  process.stdout.write(JSON.stringify({rows, spent: nodes['metric-spent'].textContent})); return;\n"
      "  const cards = nodes['catalog-list'].children.map(describe);")
    completed = subprocess.run(["node", "-e", program, str(UI_SOURCE), ""], check=True, capture_output=True, text=True)
    result = json.loads(completed.stdout)
    assert "0.003 TestUSD" in result["rows"][0] and "0.001 TestUSD" in result["rows"][1]
    assert result["rows"][2] == "—", "an order settled at another service's price is not verified"
    assert result["spent"] == "0.004 TestUSD"
