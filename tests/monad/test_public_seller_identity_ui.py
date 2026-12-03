"""The operator page shows the seller's ME ID and explains an identity refusal.

No wallet request; no network."""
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
const ids = ['message', 'purchase-id', 'purchase-status', 'result', 'tx-links', 'commerce', 'execute', 'preview',
  'service-price', 'service-select', 'csv', 'activity-list', 'activity-empty', 'catalog-list', 'flow-caption',
  'seller-identity', 'seller-identity-row'];
const element = (tag, id) => ({tag, id, value: '', textContent: '', href: '', className: '', disabled: false,
  hidden: false, style: {}, dataset: {}, children: [], replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }, scrollIntoView() {}});
const nodes = Object.fromEntries(ids.map(id => [id, element('div', id)]));
nodes['csv'].value = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales';
const status = {owner: OWNER, chain_id: 400, token: '0x' + '22'.repeat(20), executor: '0x' + '33'.repeat(20),
  payee: '0x' + '44'.repeat(20), mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.001'}, onboarding: {phase: 'ready'}, commerce: null};
if (options.identity !== undefined) status.service_identity = options.identity;
const services = {items: [
  {offering_id: 'csv-reconciliation-v1', name: 'CSV expense reconciliation', price_usd: '0.001', within_mandate: true}]};
const refusal = {state: 'identity_refused', reason_code: 'SERVICE_IDENTITY_UNVERIFIED',
  offering_id: 'csv-reconciliation-v1', service_identity: {verified: false, reason_code: 'ME_ID_NOT_BOUND'}};
async function fetch(path, request = {}) {
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') return reply(status);
  if (path.startsWith('/api/services')) return reply(services);
  if (path === '/api/activity') return reply({activities: []});
  if (path === '/api/preview') return reply(options.refuse ? refusal
    : {preview_id: 'preview-1', offering_id: 'csv-reconciliation-v1'});
  throw new Error('unexpected fetch ' + path);
}
const document = {readyState: 'complete', title: '', documentElement: {lang: ''},
  getElementById(id) { return nodes[id]; }, querySelectorAll() { return []; },
  createElement(tag) { return element(tag); }, addEventListener() {}};
const settle = async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); };
async function main() {
  const context = {console, document, fetch, TextEncoder, crypto: {randomUUID: () => 'id-1'},
    window: {okxwallet: {on() {}, async request() { throw new Error('no wallet use'); }}},
    location: {search: options.search || ''}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await settle();
  const shown = {text: nodes['seller-identity'].textContent, hidden: nodes['seller-identity-row'].hidden};
  await ui.preview();
  await settle();
  process.stdout.write(JSON.stringify({shown, message: nodes['message'].textContent,
    previewId: ui.state().preview_id}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''

VERIFIED = {"verified": True, "reason_code": None, "me_id": "2611260361166", "kyc_level": "KYC_LEVEL_TWO",
            "min_kyc_level": "KYC_LEVEL_TWO", "region_id": "me_earth", "binding": "primary"}


def _run(**options) -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), json.dumps(options)],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_has_a_seller_identity_row():
    html = (ROOT / "index.html").read_text()
    assert 'id="seller-identity"' in html and 'id="seller-identity-row"' in html


def test_verified_seller_identity_is_shown():
    shown = _run(identity=VERIFIED)["shown"]
    assert shown["hidden"] is False
    assert shown["text"] == "Verified · ME ID 2611260361166 · KYC level 2 · region me_earth"


def test_unverified_seller_identity_shows_its_reason():
    shown = _run(identity={"verified": False, "reason_code": "ME_ID_KYC_INSUFFICIENT", "kyc_level": "KYC_LEVEL_ONE",
                           "min_kyc_level": "KYC_LEVEL_TWO"})["shown"]
    assert shown["text"] == "Not verified · ME_ID_KYC_INSUFFICIENT · new purchases are refused"


def test_monad_status_hides_the_row():
    assert _run()["shown"]["hidden"] is True


def test_identity_refusal_is_explained_and_no_quote_is_kept():
    result = _run(identity=VERIFIED, refuse=True)
    assert result["message"] == ("The seller's ME ID could not be verified (ME_ID_NOT_BOUND), "
                                 "so this purchase was refused. Nothing was paid.")
    assert result["previewId"] is None


def test_chinese_labels():
    result = _run(identity=VERIFIED, refuse=True, search="?lang=zh")
    assert result["shown"]["text"] == "已核验 · ME ID 2611260361166 · KYC 2 级 · 地区 me_earth"
    assert result["message"] == "无法核验卖方的 ME ID（ME_ID_NOT_BOUND），本次购买已拒绝，没有付款。"
