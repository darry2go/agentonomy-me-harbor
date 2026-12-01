"""The purchase panel shows the configured price, visible progress, and reconciles
the same order automatically once the payment is final; no network access."""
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
const PRICE = process.argv[2];
const SETTLED_ATOMIC = process.argv[3];
const OWNER = '0x1111111111111111111111111111111111111111';
const TOKEN = '0x2222222222222222222222222222222222222222';
const EXECUTOR = '0x3333333333333333333333333333333333333333';
const PAYEE = '0x4444444444444444444444444444444444444444';
const PAYMENT_HASH = '0x' + 'cc'.repeat(32);
const ids = ['connect', 'switch-network', 'wallet-verify', 'grant-verify', 'budget-bind', 'allowance-approve',
  'allowance-verify', 'allowance-hash', 'preview', 'execute', 'purchase-query', 'purchase-recover', 'purchase-id',
  'revoke-prepare', 'revoke-chain', 'revoke-verify', 'revoke-hash', 'csv', 'message', 'phase', 'owner', 'chain',
  'mode', 'token', 'executor', 'payee', 'terms', 'allowance-status', 'purchase-status', 'core-revoked',
  'chain-revoked', 'commerce', 'tx-links', 'wallet-help', 'result', 'network-label', 'network-note', 'service-price'];
const nodes = Object.fromEntries(ids.map(id => [id, {id, value: '', textContent: '', disabled: false, style: {},
  children: [], replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); }}]));
nodes['csv'].value = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales';
const provider = {on() {}, async request({method}) {
  if (method === 'eth_requestAccounts' || method === 'eth_accounts') return [OWNER];
  if (method === 'eth_chainId') return '0x190';
  throw new Error('unexpected provider method ' + method);
}};
const status = {owner: OWNER, chain_id: 400, token: TOKEN, executor: EXECUTOR, execution_signer: OWNER,
  payee: PAYEE, mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: PRICE}, onboarding: {phase: 'ready'}, commerce: null};
const pendingSettlement = {verified: false, status: 'pending', transaction_hash: PAYMENT_HASH};
const verifiedSettlement = {transaction_hash: PAYMENT_HASH, status: 'verified', verified: true, chain_id: 400,
  receipt_status: 1, two_rpc_verified: true, amount_atomic: SETTLED_ATOMIC, token: TOKEN};
const order = (state, settlement, service_result = null) => ({purchase_id: 'purchase-1', preview_id: 'preview-1',
  state, input_hash: '0x' + '11'.repeat(32), settlement, service_result});
const calls = [];
let duringExecute = null;
let recoverCount = 0;
async function fetch(path, options = {}) {
  calls.push(path);
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') return reply(status);
  if (path === '/api/preview') return reply({preview_id: 'preview-1'});
  if (path === '/api/execute') {
    duringExecute = {button: nodes['execute'].textContent, disabled: nodes['execute'].disabled,
                     message: nodes['message'].textContent};
    return reply(order('payment_submitted', pendingSettlement));
  }
  if (path === '/api/purchases/purchase-1/recover') {
    recoverCount += 1;
    return reply(recoverCount === 1 ? order('payment_submitted', pendingSettlement)
                                    : order('delivered', verifiedSettlement, {rows: 1}));
  }
  throw new Error('unexpected fetch ' + path);
}
const timers = [];
function setTimeout(fn, ms) { timers.push({fn, ms}); return timers.length; }
function clearTimeout() {}
const document = {readyState: 'complete', getElementById(id) { return nodes[id]; },
  createElement(tag) { return {tag, textContent: '', href: '', target: '', rel: ''}; }, addEventListener() {}};
async function fire() {
  const timer = timers.shift();
  if (!timer) return null;
  await timer.fn();
  for (let i = 0; i < 5; i += 1) await Promise.resolve();
  return timer.ms;
}
async function main() {
  const context = {console, document, fetch, TextEncoder, setTimeout, clearTimeout,
                   crypto: {randomUUID: () => 'id-1'}, window: {okxwallet: provider},
                   location: {search: '?lang=zh'}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await ui.connect();
  const labels = {price: nodes['service-price'].textContent, button: nodes['execute'].textContent};
  await ui.preview();
  await ui.execute();
  const submitted = {state: ui.state().purchase_state, message: nodes['message'].textContent,
    button: nodes['execute'].textContent, link: nodes['tx-links'].children.map(c => c.href).join(' '),
    scheduled: timers.length};
  const firstDelay = await fire();
  const stillPending = {state: ui.state().purchase_state, scheduled: timers.length};
  await fire();
  const delivered = {state: ui.state().purchase_state, message: nodes['message'].textContent,
    commerce: nodes['commerce'].textContent, scheduled: timers.length};
  process.stdout.write(JSON.stringify({labels, duringExecute, submitted, firstDelay, stillPending, delivered,
    executeCalls: calls.filter(p => p === '/api/execute').length, recoverCount}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''


def _run(price: str, settled_atomic: str) -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), price, settled_atomic],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_does_not_hardcode_a_service_price():
    html = (ROOT / "index.html").read_text()
    assert "0.30" not in html
    assert 'id="service-price"' in html


def test_price_labels_follow_the_configured_service_price():
    result = _run("0.001", "1000")
    assert result["labels"]["price"] == "固定服务 · 0.001 TestUSD"
    assert result["labels"]["button"] == "确认购买 · 0.001 TestUSD"


def test_purchase_shows_progress_and_the_pending_payment():
    result = _run("0.001", "1000")
    assert result["duringExecute"]["disabled"] is True
    assert result["duringExecute"]["button"] == "支付中…"
    assert "KMS" in result["duringExecute"]["message"]
    submitted = result["submitted"]
    assert submitted["state"] == "payment_submitted"
    assert "cc" * 32 in submitted["message"] and "确认" in submitted["message"]
    assert submitted["link"].endswith("cc" * 32)
    assert submitted["button"] == "确认购买 · 0.001 TestUSD"


def test_final_payment_is_reconciled_on_the_same_order_without_a_new_payment():
    result = _run("0.001", "1000")
    assert result["submitted"]["scheduled"] == 1 and result["firstDelay"] > 0
    assert result["stillPending"] == {"state": "payment_submitted", "scheduled": 1}
    delivered = result["delivered"]
    assert delivered["state"] == "delivered" and delivered["scheduled"] == 0
    assert "付款已复验" in delivered["commerce"] and "0.001 TestUSD" in delivered["commerce"]
    assert result["executeCalls"] == 1 and result["recoverCount"] == 2


def test_settlement_for_a_different_amount_is_not_shown_as_verified():
    result = _run("0.001", "300000")
    assert "付款已复验" not in result["delivered"]["commerce"]
