"""The page explains the accountable purchase path: a stepper for the owner's
authorization, live budget metrics and a pipeline that follows the latest order.
Everything is derived from server state; no network access."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2] / "examples/monad_commerce/public_web"
UI_SOURCE = ROOT / "app.js"
FLOW = ["owner", "mandate", "agent", "policy", "kms", "chain", "finality", "delivery"]
STEPS = ["wallet", "core_grant", "budget_grant", "allowance"]
METRICS = ["cap", "per", "price", "spent", "orders", "expiry"]

PROGRAM = r'''
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const options = JSON.parse(process.argv[2]);
const OWNER = '0x1111111111111111111111111111111111111111';
const TOKEN = '0x2222222222222222222222222222222222222222';
const FLOW = %FLOW%;
const STEPS = %STEPS%;
const METRICS = %METRICS%;
const ids = ['message', 'purchase-id', 'purchase-status', 'result', 'tx-links', 'commerce', 'execute', 'preview',
  'service-price', 'csv', 'activity-list', 'activity-empty', 'flow-caption',
  ...FLOW.map(n => 'flow-' + n), ...STEPS.map(n => 'step-' + n), ...STEPS.map(n => 'step-' + n + '-status'),
  ...METRICS.map(n => 'metric-' + n)];
const element = (tag, id) => ({tag, id, value: '', textContent: '', href: '', className: '', disabled: false,
  style: {}, dataset: {}, children: [], replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }});
const nodes = Object.fromEntries(ids.map(id => [id, element('div', id)]));
nodes['csv'].value = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales';
const status = {owner: OWNER, chain_id: 400, token: TOKEN, executor: '0x' + '33'.repeat(20),
  execution_signer: OWNER, payee: '0x' + '44'.repeat(20), mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.001'},
  onboarding: {phase: options.phase, grant_expires_at: options.expires}, commerce: null};
const verified = hash => ({transaction_hash: hash, status: 'verified', verified: true, chain_id: 400,
  receipt_status: 1, two_rpc_verified: true, amount_atomic: '1000', token: TOKEN});
const pending = hash => ({verified: false, status: 'pending', transaction_hash: hash});
const activities = (options.orders || []).map((order, index) => ({purchase_id: 'order-' + index,
  channel: order.channel, recorded_at: '2026-12-01T10:00:00Z',
  purchase: {purchase_id: 'order-' + index, state: order.state,
    settlement: order.state === 'delivered' ? verified('0x' + String(index).repeat(64))
                                            : pending('0x' + String(index).repeat(64))}}));
async function fetch(path) {
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') return reply(status);
  if (path === '/api/activity') return reply({activities});
  if (path === '/api/preview') return reply({preview_id: 'preview-1'});
  if (path === '/api/execute') return reply({purchase_id: 'order-new', preview_id: 'preview-1',
    state: 'payment_submitted', settlement: pending('0x' + 'cc'.repeat(32))});
  throw new Error('unexpected fetch ' + path);
}
const provider = {on() {}, async request({method}) {
  if (method === 'eth_requestAccounts' || method === 'eth_accounts') return [OWNER];
  if (method === 'eth_chainId') return '0x190';
  throw new Error('unexpected provider method ' + method);
}};
const document = {readyState: 'complete', title: '', documentElement: {lang: ''},
  getElementById(id) { return nodes[id]; }, querySelectorAll() { return []; },
  createElement(tag) { return element(tag); }, addEventListener() {}};
const settle = async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); };
const snapshot = () => ({
  flow: Object.fromEntries(FLOW.map(n => [n, nodes['flow-' + n].dataset.state])),
  steps: Object.fromEntries(STEPS.map(n => [n, [nodes['step-' + n].dataset.state,
                                               nodes['step-' + n + '-status'].textContent]])),
  metrics: Object.fromEntries(METRICS.map(n => [n, nodes['metric-' + n].textContent])),
  caption: nodes['flow-caption'].textContent});
async function main() {
  const context = {console, document, fetch, TextEncoder, crypto: {randomUUID: () => 'id-1'},
                   window: {okxwallet: provider}, location: {search: options.search || ''}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await settle();
  const initial = snapshot();
  let afterExecute = null;
  if (options.execute) {
    await ui.connect();
    await ui.preview();
    await ui.execute();
    afterExecute = snapshot();
  }
  process.stdout.write(JSON.stringify({initial, afterExecute}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''.replace("%FLOW%", json.dumps(FLOW)).replace("%STEPS%", json.dumps(STEPS)).replace("%METRICS%", json.dumps(METRICS))

FUTURE = "2099-01-01T00:00:00+00:00"


def _run(**options) -> dict:
    options.setdefault("expires", FUTURE)
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), json.dumps(options)],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_has_pipeline_metrics_stepper_and_guarantees():
    html = (ROOT / "index.html").read_text()
    for name in FLOW:
        assert f'id="flow-{name}"' in html
    for name in STEPS:
        assert f'id="step-{name}"' in html and f'id="step-{name}-status"' in html
    for name in METRICS:
        assert f'id="metric-{name}"' in html
    assert html.count('class="guarantee"') == 4
    # The CSP allows only same-origin styles and scripts: no inline styles or remote assets.
    assert not re.search(r"\sstyle=", html) and "<style" not in html
    assert "https://" not in html and "http://" not in html


def test_stepper_follows_the_core_phase():
    steps = _run(phase="budget_grant")["initial"]["steps"]
    assert [steps[n][0] for n in STEPS] == ["done", "done", "current", "todo"]
    assert steps["wallet"][1] == "Done" and steps["budget_grant"][1] == "Your turn"
    zh = _run(phase="budget_grant", search="?lang=zh")["initial"]["steps"]
    assert zh["wallet"][1] == "已完成" and zh["budget_grant"][1] == "待操作"


def test_ready_phase_completes_every_step_and_the_mandate():
    initial = _run(phase="ready")["initial"]
    assert all(initial["steps"][n][0] == "done" for n in STEPS)
    assert initial["flow"]["owner"] == "done" and initial["flow"]["mandate"] == "done"
    assert initial["flow"]["agent"] == "active" and initial["flow"]["delivery"] == "idle"


def test_metrics_show_terms_verified_spend_and_channels():
    metrics = _run(phase="ready", orders=[{"channel": "mcp", "state": "delivered"},
                                          {"channel": "mcp", "state": "delivered"},
                                          {"channel": "web", "state": "payment_submitted"}])["initial"]["metrics"]
    assert metrics["cap"] == "1.00 TestUSD" and metrics["per"] == "0.50 TestUSD"
    assert metrics["price"] == "0.001 TestUSD"
    # Only payments verified against the configured amount count as spend.
    assert metrics["spent"] == "0.002 TestUSD"
    assert metrics["orders"] == "3 · MCP 2"
    assert re.fullmatch(r"\d+d \d+h", metrics["expiry"]), metrics["expiry"]


def test_expired_grant_is_reported():
    metrics = _run(phase="ready", expires="2000-01-01T00:00:00+00:00")["initial"]["metrics"]
    assert metrics["expiry"] == "Expired"


def test_pipeline_follows_the_latest_order():
    delivered = _run(phase="ready", orders=[{"channel": "mcp", "state": "delivered"}])["initial"]
    assert set(delivered["flow"].values()) == {"done"}
    result = _run(phase="ready", execute=True)
    flow = result["afterExecute"]["flow"]
    assert [flow[n] for n in FLOW] == ["done"] * 6 + ["active", "idle"]
    assert "CometBFT" in result["afterExecute"]["caption"]
