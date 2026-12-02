"""Services Core allows can be bought from the purchase panel: the catalogue
card selects the service, the quote names it, and a settlement is shown as
verified only at that service's own price. Outside services keep the "try"
refusal demo. No wallet request; no network."""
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
const options = JSON.parse(process.argv[2]);
const OWNER = '0x1111111111111111111111111111111111111111';
const TOKEN = '0x2222222222222222222222222222222222222222';
const HASH = '0x' + 'cc'.repeat(32);
const ids = ['message', 'purchase-id', 'purchase-status', 'result', 'tx-links', 'commerce', 'execute', 'preview',
  'service-price', 'service-select', 'csv', 'activity-list', 'activity-empty', 'catalog-list', 'flow-caption'];
const element = (tag, id) => ({tag, id, value: '', textContent: '', href: '', className: '', disabled: false,
  hidden: false, style: {}, dataset: {}, children: [], replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }, scrollIntoView() { scrolled.push(this.id); }});
const scrolled = [];
const nodes = Object.fromEntries(ids.map(id => [id, element('div', id)]));
nodes['csv'].value = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales';
const status = {owner: OWNER, chain_id: 400, token: TOKEN, executor: '0x' + '33'.repeat(20),
  execution_signer: OWNER, payee: '0x' + '44'.repeat(20), mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.001'}, onboarding: {phase: 'ready'}, commerce: null};
const services = {items: [
  {offering_id: 'cashflow-forecast-v1', name: 'Cash-flow forecast', price_usd: '0.008', within_mandate: false},
  {offering_id: 'csv-reconciliation-v1', name: 'CSV expense reconciliation', price_usd: '0.001', within_mandate: true},
  {offering_id: 'cashflow-summary-v1', name: 'Monthly cash-flow summary', price_usd: '0.002', within_mandate: true}]};
const calls = [];
async function fetch(path, request = {}) {
  calls.push([request.method || 'GET', path, request.body ? JSON.parse(request.body) : null]);
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') return reply(status);
  if (path.startsWith('/api/services')) return reply(services);
  if (path === '/api/activity') return reply({activities: []});
  if (path === '/api/preview') {
    const body = JSON.parse(request.body);
    return reply({preview_id: 'preview-' + body.offering_id, offering_id: body.offering_id});
  }
  if (path === '/api/execute') return reply({purchase_id: 'order-1', preview_id: 'preview-cashflow-summary-v1',
    offering_id: 'cashflow-summary-v1', state: 'delivered', service_result: {months: []},
    settlement: {transaction_hash: HASH, status: 'verified', verified: true, chain_id: 400, receipt_status: 1,
                 two_rpc_verified: true, amount_atomic: options.settled, token: TOKEN}});
  throw new Error('unexpected fetch ' + path);
}
const document = {readyState: 'complete', title: '', documentElement: {lang: ''},
  getElementById(id) { return nodes[id]; }, querySelectorAll() { return []; },
  createElement(tag) { return element(tag); }, addEventListener() {}};
const settle = async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); };
const card = name => nodes['catalog-list'].children.find(c => c.children.some(p => p.textContent === name));
const part = (node, cls) => node.children.find(c => c.className === cls);
async function main() {
  const context = {console, document, fetch, TextEncoder, crypto: {randomUUID: () => 'id-1'},
    window: {okxwallet: {on() {}, async request() { throw new Error('no wallet use'); }}},
    location: {search: options.search || ''}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await settle();
  const select = nodes['service-select'];
  const before = {price: nodes['service-price'].textContent,
    options: select.children.map(o => [o.value, o.textContent]), value: select.value,
    csvBuy: part(card('CSV expense reconciliation'), 'catalog-buy').textContent,
    outsideTry: part(card('Cash-flow forecast'), 'catalog-action').textContent,
    outsideBuy: !!part(card('Cash-flow forecast'), 'catalog-buy')};
  await part(card('Monthly cash-flow summary'), 'catalog-buy').onclick();
  const picked = {value: select.value, price: nodes['service-price'].textContent, scrolled,
                  button: nodes['execute'].textContent};
  await ui.preview();
  await ui.execute();
  await settle();
  const paid = {commerce: nodes['commerce'].textContent, status: nodes['purchase-status'].textContent};
  const posts = calls.filter(c => c[0] === 'POST' && c[1] !== '/api/session').map(c => [c[1], c[2]]);
  select.value = 'csv-reconciliation-v1';
  await select.onchange();
  process.stdout.write(JSON.stringify({before, picked, posts, paid, back: nodes['service-price'].textContent,
    previewAfterSwitch: ui.state().preview_id}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''


def _run(**options) -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), json.dumps({"settled": "2000", **options})],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_has_a_service_selector():
    html = (ROOT / "index.html").read_text()
    assert 'id="service-select"' in html and 'for="service-select"' in html


def test_only_allowed_services_are_buyable_and_reconciliation_is_the_default():
    before = _run()["before"]
    assert before["value"] == "csv-reconciliation-v1"
    assert before["options"] == [["csv-reconciliation-v1", "CSV expense reconciliation"],
                                 ["cashflow-summary-v1", "Monthly cash-flow summary"]]
    assert before["price"] == "CSV expense reconciliation · 0.001 TestUSD"
    assert before["csvBuy"] == "Buy this service" and before["outsideTry"] == "Try to buy"
    assert before["outsideBuy"] is False


def test_buying_a_selected_service_quotes_it_and_verifies_its_own_price():
    result = _run()
    assert result["picked"]["value"] == "cashflow-summary-v1"
    assert result["picked"]["price"] == "Monthly cash-flow summary · 0.002 TestUSD"
    assert result["picked"]["scrolled"] == ["service-select"]
    assert "0.002 TestUSD" in result["picked"]["button"]
    assert result["posts"][0] == ["/api/preview", {"offering_id": "cashflow-summary-v1",
                                                   "csv_text": result["posts"][0][1]["csv_text"],
                                                   "idempotency_key": "id-1"}]
    assert result["posts"][1] == ["/api/execute", {"preview_id": "preview-cashflow-summary-v1"}]
    assert result["paid"]["status"] == "delivered"
    assert "0.002 TestUSD" in result["paid"]["commerce"] and "0x" + "cc" * 32 in result["paid"]["commerce"]


def test_a_settlement_at_another_price_is_not_shown_as_verified():
    result = _run(settled="1000")
    assert result["paid"]["status"] == "delivered"
    assert "0x" + "cc" * 32 not in result["paid"]["commerce"]


def test_switching_service_starts_a_fresh_quote():
    result = _run()
    assert result["back"] == "CSV expense reconciliation · 0.001 TestUSD"
    assert result["previewAfterSwitch"] is None


def test_chinese_labels():
    result = _run(search="?lang=zh")
    assert result["before"]["csvBuy"] == "购买此服务"
    assert result["picked"]["price"] == "Monthly cash-flow summary · 0.002 TestUSD"
