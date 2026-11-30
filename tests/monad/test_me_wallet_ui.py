"""The external-wallet page follows the server's configured chain: Monad (10143) or ME (400)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess

UI_SOURCE = Path(__file__).resolve().parents[2] / "examples/monad_commerce/public_web/app.js"

PROGRAM = r'''
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const CHAIN = Number(process.argv[2]);
const OWNER = '0x1111111111111111111111111111111111111111';
const TOKEN = '0x2222222222222222222222222222222222222222';
const EXECUTOR = '0x3333333333333333333333333333333333333333';
const PAYEE = '0x4444444444444444444444444444444444444444';
const ids = ['connect', 'switch-network', 'wallet-verify', 'grant-verify', 'budget-bind',
  'allowance-approve', 'allowance-verify', 'allowance-hash', 'preview', 'execute',
  'purchase-query', 'purchase-recover', 'purchase-id', 'revoke-prepare', 'revoke-chain', 'revoke-verify',
  'revoke-hash', 'csv', 'message', 'phase', 'owner', 'chain', 'token', 'executor', 'payee', 'terms',
  'allowance-status', 'purchase-status', 'core-revoked', 'chain-revoked', 'result', 'commerce',
  'tx-links', 'wallet-help', 'network-label', 'network-note'];
const nodes = Object.fromEntries(ids.map(id => [id, {id, value: '', textContent: '', disabled: false,
  readOnly: false, style: {}, hidden: false, children: [],
  replaceChildren(...c) { this.children = c; }, append(...c) { this.children.push(...c); }}]));
const document = {readyState: 'complete', title: '', getElementById: id => nodes[id],
  createElement: tag => ({tag, textContent: '', href: '', children: [], append(...c) { this.children.push(...c); }}),
  addEventListener() {}};
let chain = '0x1';
const added = [];
const provider = {on() {}, async request({method, params}) {
  if (method === 'eth_requestAccounts' || method === 'eth_accounts') return [OWNER];
  if (method === 'eth_chainId') return chain;
  if (method === 'wallet_switchEthereumChain') { const e = new Error('unknown chain'); e.code = 4902; throw e; }
  if (method === 'wallet_addEthereumChain') { added.push(params[0]); chain = params[0].chainId; return null; }
  throw new Error('unexpected ' + method);
}};
const status = {owner: OWNER, chain_id: CHAIN, token: TOKEN, executor: EXECUTOR, execution_signer: OWNER,
  payee: PAYEE, mode: CHAIN === 400 ? 'me_testnet' : 'monad_testnet', token_symbol: 'TestUSD',
  terms: {total: '1.00', per_payment: '0.50', price: '0.30'}, onboarding: {phase: 'wallet'}, commerce: null};
async function fetch(path) {
  if (path === '/api/session') return {ok: true, status: 200, async json() { return {}; }};
  if (path === '/api/status') return {ok: true, status: 200, async json() { return status; }};
  throw new Error('unexpected fetch ' + path);
}
const approvalData = '0x095ea7b3' + EXECUTOR.slice(2).padStart(64, '0') + (1000000).toString(16).padStart(64, '0');
const tx = chainId => ({transaction: {from: OWNER, to: TOKEN, value: '0x0', data: approvalData, chainId,
  gas: '0x5208', gasPrice: '0xf'}});
const invalid = fn => { try { fn(); return false; } catch (_) { return true; } };
async function main() {
  const context = {console, document, fetch, TextEncoder, crypto: {randomUUID: () => 'id-1'}, window: {okxwallet: provider}};
  vm.runInNewContext(source, context, {filename: 'app.js'});
  const ui = context.PublicWalletUI;
  await ui.init();
  await ui.switchNetwork();
  const connected = await ui.connect();
  const expected = {owner: OWNER, chain_id: CHAIN, token: TOKEN, executor: EXECUTOR};
  const own = '0x' + CHAIN.toString(16);
  const other = CHAIN === 400 ? '0x279f' : '0x190';
  console.log(JSON.stringify({
    added, connected, state_chain: ui.state().chain_id,
    allowance_chain: ui.validateAllowanceTransaction(tx(own), expected).chainId,
    other_chain_rejected: invalid(() => ui.validateAllowanceTransaction(tx(other), expected)),
    unknown_chain_rejected: invalid(() => ui.validateAllowanceTransaction(tx('0x1'),
      {...expected, chain_id: 1})),
    network_label: nodes['network-label'].textContent,
  }));
}
main().catch(error => { console.error(error); process.exit(1); });
'''


def _run(chain_id: int) -> dict:
    completed = subprocess.run(["node", "-e", PROGRAM, str(UI_SOURCE), str(chain_id)],
                               check=True, capture_output=True, text=True)
    return json.loads(completed.stdout)


def test_me_page_adds_and_enforces_chain_400():
    result = _run(400)
    assert result["added"] == [{
        "chainId": "0x190", "chainName": "ME Testnet",
        "nativeCurrency": {"name": "MEC", "symbol": "MEC", "decimals": 18},
        "rpcUrls": ["http://118.175.0.249:8545"],
        "blockExplorerUrls": ["https://www.explorer-testnet.me"],
    }]
    assert result["connected"] is True and result["state_chain"] == "0x190"
    assert result["allowance_chain"] == "0x190"
    assert result["other_chain_rejected"] and result["unknown_chain_rejected"]
    assert result["network_label"] == "ME Testnet · 400"


def test_monad_page_is_unchanged():
    result = _run(10143)
    assert result["added"][0]["chainId"] == "0x279f" and result["added"][0]["chainName"] == "Monad Testnet"
    assert result["allowance_chain"] == "0x279f" and result["other_chain_rejected"]
    assert result["network_label"] == "Monad Testnet · 10143"
