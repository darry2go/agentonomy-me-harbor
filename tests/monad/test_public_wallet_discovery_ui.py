"""The page discovers browser wallets with EIP-6963 (plus the legacy OKX and
window.ethereum injections), prefers OKX, lets the operator pick one, and sends
wallet requests only to the picked wallet. No network access."""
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
const ids = ['connect', 'switch-network', 'message', 'wallet-select', 'wallet-address', 'wallet-chain', 'wallet-help'];
const element = (tag, id) => ({tag, id, value: '', textContent: '', href: '', className: '', disabled: false,
  hidden: false, style: {}, dataset: {}, children: [], replaceChildren(...c) { this.children = c; },
  append(...c) { this.children.push(...c); }});
const nodes = Object.fromEntries(ids.map(id => [id, element('div', id)]));
const used = [];
const makeProvider = name => ({name, on() {}, async request({method}) {
  used.push([name, method]);
  if (method === 'eth_requestAccounts' || method === 'eth_accounts') return [OWNER];
  if (method === 'eth_chainId') return '0x190';
  throw new Error('unexpected ' + method);
}});
const status = {owner: OWNER, chain_id: 400, token: '0x' + '22'.repeat(20), executor: '0x' + '33'.repeat(20),
  execution_signer: OWNER, payee: '0x' + '44'.repeat(20), mode: 'me_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.001'}, onboarding: {phase: 'ready'}, commerce: null};
async function fetch(path) {
  const reply = body => ({ok: true, status: 200, async json() { return body; }});
  if (path === '/api/session') return reply({});
  if (path === '/api/status') return reply(status);
  if (path === '/api/activity') return reply({activities: []});
  if (path.startsWith('/api/services')) return reply({items: []});
  throw new Error('unexpected fetch ' + path);
}
const listeners = {};
const announced = (options.announce || []).map(([name, rdns]) => ({
  info: {uuid: 'uuid-' + rdns, name, rdns, icon: 'data:image/svg+xml,<svg/>'}, provider: makeProvider(name)}));
class Event { constructor(type) { this.type = type; } }
class CustomEvent extends Event { constructor(type, init) { super(type); this.detail = init && init.detail; } }
const window = {
  addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  dispatchEvent(event) {
    if (event.type === 'eip6963:requestProvider') {
      for (const detail of announced) for (const fn of listeners['eip6963:announceProvider'] || []) fn({detail});
    }
    return true;
  }};
if (options.okx) window.okxwallet = makeProvider('OKX legacy');
if (options.ethereum) window.ethereum = Object.assign(makeProvider('Injected'), {isMetaMask: false});
const document = {readyState: 'complete', title: '', documentElement: {lang: ''},
  getElementById(id) { return nodes[id]; }, querySelectorAll() { return []; },
  createElement(tag) { return element(tag); }, addEventListener() {}};
const settle = async () => { for (let i = 0; i < 10; i += 1) await Promise.resolve(); };
async function main() {
  const context = {console, document, fetch, TextEncoder, Event, CustomEvent, window,
                   crypto: {randomUUID: () => 'id-1'}, location: {search: options.search || ''}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await settle();
  const select = nodes['wallet-select'];
  const before = {options: select.children.map(o => o.textContent), value: select.value, hidden: select.hidden,
                  message: nodes['message'].textContent, connect: nodes['connect'].textContent};
  if (options.pick) {
    select.value = select.children.find(o => o.textContent === options.pick).value;
    await select.onchange();
  }
  const connected = await ui.connect();
  process.stdout.write(JSON.stringify({before, connected, used, message: nodes['message'].textContent,
    wallet: nodes['wallet-address'].textContent}));
}
main().catch(error => { console.error(error); process.exit(1); });
'''


def _run(**options) -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), json.dumps(options)],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_static_page_has_a_wallet_picker_and_generic_copy():
    html = (ROOT / "index.html").read_text()
    assert 'id="wallet-select"' in html
    assert "Connect wallet" in html and "OKX wallet does all signing" not in html


def test_discovered_wallets_are_listed_and_okx_is_preferred():
    result = _run(okx=True, announce=[["MetaMask", "io.metamask"], ["Rabby Wallet", "io.rabby"],
                                      ["OKX Wallet", "com.okex.wallet"]])
    before = result["before"]
    assert before["options"] == ["OKX Wallet", "MetaMask", "Rabby Wallet"], "OKX first, no duplicate legacy entry"
    assert before["hidden"] is False
    assert result["connected"] is True
    assert {name for name, _ in result["used"]} == {"OKX Wallet"}


def test_picking_a_wallet_routes_every_request_to_it():
    result = _run(okx=True, announce=[["MetaMask", "io.metamask"], ["OKX Wallet", "com.okex.wallet"]],
                  pick="MetaMask")
    assert result["connected"] is True
    assert {name for name, _ in result["used"]} == {"MetaMask"}
    assert result["wallet"].lower() == "0x" + "11" * 20


def test_without_okx_the_first_discovered_wallet_is_used():
    result = _run(announce=[["Rabby Wallet", "io.rabby"]])
    assert result["before"]["options"] == ["Rabby Wallet"]
    assert {name for name, _ in result["used"]} == {"Rabby Wallet"}


def test_legacy_injected_wallet_still_works_without_eip6963():
    result = _run(ethereum=True)
    assert result["before"]["options"] == ["Browser wallet"]
    assert result["connected"] is True and {name for name, _ in result["used"]} == {"Injected"}


def test_no_wallet_explains_which_wallets_work():
    result = _run()
    assert result["connected"] is False
    assert result["before"]["hidden"] is True
    assert "MetaMask" in result["message"] and "OKX" in result["message"]
    zh = _run(search="?lang=zh")
    assert "MetaMask" in zh["message"] and "钱包" in zh["message"]
