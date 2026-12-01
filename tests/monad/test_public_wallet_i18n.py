"""The public wallet page defaults to English and switches to Chinese with ?lang=zh;
no browser storage, no network access."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2] / "examples/monad_commerce/public_web"
UI_SOURCE = ROOT / "app.js"
CJK = re.compile(r"[一-鿿]")

PROGRAM = r'''
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const SEARCH = process.argv[2];
const OWNER = '0x1111111111111111111111111111111111111111';
const TOKEN = '0x2222222222222222222222222222222222222222';
const PAYMENT_HASH = '0x' + 'cc'.repeat(32);
const ids = ['connect', 'switch-network', 'wallet-verify', 'grant-verify', 'budget-bind', 'allowance-approve',
  'allowance-verify', 'allowance-hash', 'preview', 'execute', 'purchase-query', 'purchase-recover', 'purchase-id',
  'revoke-prepare', 'revoke-chain', 'revoke-verify', 'revoke-hash', 'csv', 'message', 'phase', 'owner', 'chain',
  'mode', 'token', 'executor', 'payee', 'terms', 'allowance-status', 'purchase-status', 'core-revoked',
  'chain-revoked', 'commerce', 'tx-links', 'wallet-help', 'result', 'network-label', 'service-price',
  'wallet-address', 'wallet-chain', 'lang-switch'];
const nodes = Object.fromEntries(ids.map(id => [id, {id, value: '', textContent: '', href: '', disabled: false,
  style: {}, children: [], dataset: {}, replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }}]));
nodes['csv'].value = 'transaction_id,date,description,amount,currency,category\n1,2026-10-03,Sale,10.00,USD,sales';
// Static elements are translated through their data-i18n keys.
const staticNodes = [{dataset: {i18n: 'work_heading'}, textContent: ''},
                     {dataset: {i18nPlaceholder: 'purchase_id_placeholder'}, placeholder: ''}];
const provider = {on() {}, async request({method}) {
  if (method === 'eth_requestAccounts' || method === 'eth_accounts') return [OWNER];
  if (method === 'eth_chainId') return '0x190';
  throw new Error('unexpected provider method ' + method);
}};
const status = {owner: OWNER, chain_id: 400, token: TOKEN, executor: '0x' + '33'.repeat(20),
  execution_signer: OWNER, payee: '0x' + '44'.repeat(20), mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.001'}, onboarding: {phase: 'ready'}, commerce: null};
async function fetch(path) {
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') {
    if (process.argv[3] === 'offline') throw new Error('status unavailable');
    return reply(status);
  }
  if (path === '/api/preview') return reply({preview_id: 'preview-1'});
  if (path === '/api/execute') return reply({purchase_id: 'purchase-1', preview_id: 'preview-1',
    state: 'payment_submitted', settlement: {verified: false, status: 'pending', transaction_hash: PAYMENT_HASH}});
  throw new Error('unexpected fetch ' + path);
}
const root = {lang: ''};
const document = {readyState: 'complete', title: '', documentElement: root,
  getElementById(id) { return nodes[id]; },
  querySelectorAll(selector) {
    if (selector === '[data-i18n]') return staticNodes.filter(n => n.dataset.i18n);
    if (selector === '[data-i18n-placeholder]') return staticNodes.filter(n => n.dataset.i18nPlaceholder);
    return [];
  },
  createElement(tag) { return {tag, textContent: '', href: '', target: '', rel: ''}; }, addEventListener() {}};
async function main() {
  const context = {console, document, fetch, TextEncoder, crypto: {randomUUID: () => 'id-1'},
                   window: {okxwallet: provider}, location: {search: SEARCH}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  const initial = {message: nodes['message'].textContent, lang: root.lang, title: document.title,
    switchText: nodes['lang-switch'].textContent, switchHref: nodes['lang-switch'].href,
    heading: staticNodes[0].textContent, placeholder: staticNodes[1].placeholder,
    price: nodes['service-price'].textContent, button: nodes['execute'].textContent,
    wallet: nodes['wallet-address'].textContent};
  if (process.argv[3] === 'offline') { process.stdout.write(JSON.stringify({initial})); return; }
  await ui.connect();
  await ui.preview();
  await ui.execute();
  process.stdout.write(JSON.stringify({initial, pending: nodes['message'].textContent,
    languages: ui.languages()}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''


def _run(search: str, mode: str = "online") -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), search, mode],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_is_english_with_a_chinese_switch():
    html = (ROOT / "index.html").read_text()
    assert '<html lang="en">' in html
    assert not CJK.search(html.replace(">中文<", "><"))
    assert 'id="lang-switch"' in html and 'href="?lang=zh"' in html
    assert "data-i18n=" in html and "no monetary value" in html


def test_default_page_is_english():
    result = _run("")
    initial = result["initial"]
    assert initial["lang"] == "en"
    assert initial["switchText"] == "中文" and initial["switchHref"] == "?lang=zh"
    assert initial["price"] == "Fixed-price service · 0.001 TestUSD"
    assert initial["button"] == "Buy · 0.001 TestUSD"
    assert initial["heading"] == "CSV reconciliation report"
    for value in (initial["message"], initial["wallet"], initial["placeholder"], result["pending"]):
        assert value and not CJK.search(value), value
    assert "cc" * 32 in result["pending"] and "CometBFT" in result["pending"]


def test_lang_zh_switches_every_label_to_chinese():
    result = _run("?lang=zh")
    initial = result["initial"]
    assert initial["lang"] == "zh-CN"
    assert initial["switchText"] == "English" and initial["switchHref"] == "?lang=en"
    assert initial["price"] == "固定服务 · 0.001 TestUSD"
    assert initial["button"] == "确认购买 · 0.001 TestUSD"
    assert initial["heading"] == "CSV 对账报告" and initial["placeholder"] == "购买后显示"
    assert initial["message"] == "请连接配置的 OKX owner 钱包；所有签名和交易都需要明确点击。"
    assert "cc" * 32 in result["pending"] and CJK.search(result["pending"])


def test_unknown_language_falls_back_to_english():
    assert _run("?lang=fr")["initial"]["lang"] == "en"


def test_both_languages_define_the_same_messages():
    languages = _run("")["languages"]
    assert set(languages) == {"en", "zh"}
    assert languages["en"] == languages["zh"] and len(languages["en"]) > 50


def test_price_labels_are_translated_before_status_loads():
    initial = _run("?lang=zh", "offline")["initial"]
    assert initial["price"] == "固定服务 · — TestUSD"
    assert initial["button"] == "确认购买 · — TestUSD"
