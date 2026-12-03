# Demo video script: Agentonomy on ME Network

Target length **4:15** (hard limit 5:00). Narration is in English and the
English subtitles follow the narration word for word. Speak slowly; about 500
narration words at ~130 words per minute.

Everything shown is a **live run on ME testnet (chain 400)**. TestUSD has no
monetary value. Do not cut in screenshots from earlier runs, and do not narrate
a value the screen does not show. If a step fails on camera, stop, fix it off
camera, and re-record that scene with a new live result.

## Before you press record

1. **Nodes.** Probe the ME EVM RPC and the independent CometBFT node until five
   checks in a row succeed (the nodes drop about 5 in 6 requests on a bad day).
   Only then start or restart the operator page (`me-operator`, port 8091).
2. **Grant.** The current signed budget expires **2026-12-04 03:05 UTC**. If you
   record later, use the "fresh authorization" variant of Scene 3 and sign it
   live. The KMS session lasts 12 hours, so record within one window.
3. **Nonce window.** The signer accepts relayer nonces **5–13**. One purchase
   uses one nonce; the refusals in Scene 6 use none. Do not run rehearsal
   purchases that would empty the window.
4. **Seller ME ID.** Open the operator page and check "Seller ME ID" reads
   `Verified · ME ID 2611260361166 · KYC level 2 · region me_earth`.
5. **Agent.** Connect one AI agent (MCP client) to the local `clink_node` MCP
   server, with no other MCP clients running. Ask it to call `clink_node_status`
   off camera and confirm it is ready. Do not create a quote yet.
6. **Tabs ready:** operator page (`http://127.0.0.1:8091`, English), the agent
   window, `https://explorer.mec.me`, and the public repository
   `https://github.com/darry2go/agentonomy-me-harbor`.
7. **Never show:** AWS or KMS configuration, the private `configuration.json`,
   the state directory, raw signed messages, wallet seed or keystore, terminal
   history with credentials. Close unrelated windows and notifications.
8. **Scene 6b needs one off-camera restart** (temporary KYC level 3). Record it
   last, then restore the backup and restart again.

## Scene list

| # | Time | Scene |
|---|---|---|
| 1 | 0:00–0:20 | Hook |
| 2 | 0:20–0:50 | Problem and what ME Network adds |
| 3 | 0:50–1:30 | Owner signs the budget; seller ME ID is verified |
| 4 | 1:30–2:30 | The agent buys a service over MCP |
| 5 | 2:30–3:00 | Settlement on ME: explorer and finality check |
| 6 | 3:00–3:45 | What the agent cannot do: two live refusals |
| 7 | 3:45–4:00 | Same order, never charged twice |
| 8 | 4:00–4:15 | Close |

---

### Scene 1 · Hook (0:00–0:20)

**Screen:** Operator page header. Top right shows `ME Testnet · 400`. Slowly
scroll over the eight-step "How every payment stays accountable" strip.

**Narration:**

> AI agents can now pay for things. But who decides how much they can spend?
> And who is the seller on the other side? This is Agentonomy, accountable
> agent commerce on ME Network.

### Scene 2 · Problem and what ME adds (0:20–0:50)

**Screen:** Stay on the strip. Point to "Owner wallet", "Signed mandate",
"Core policy", "Finality check" as you mention them.

**Narration:**

> Giving an agent a private key, or an unlimited token allowance, is not
> safe. A chat message that says "yes, buy it" is not a signature. Agentonomy
> fixes three things. The owner signs a budget with their own wallet. Every
> payment is checked against that budget, on chain and off chain. And the
> seller must hold a verified ME ID before the agent may pay them.

### Scene 3 · Owner authorization and seller identity (0:50–1:30)

**Screen (budget already signed):** Scroll to "Owner authorization". Show the
four steps completed: wallet identity, business budget, on-chain budget,
TestUSD allowance. Then the sidebar: owner, executor, payee, and
**Seller ME ID: Verified · ME ID 2611260361166 · KYC level 2**.

**Screen (fresh authorization variant):** Click "Connect wallet", then each of
the four steps, approving each prompt in the wallet. Keep the wallet popup in
frame so viewers see the terms they sign.

**Narration:**

> First, the owner connects their wallet and signs a budget: one TestUSD in
> total, at most zero point five per payment, valid for one day. The same
> budget is bound to the executor contract on ME, and the owner approves a
> finite allowance, only for that contract. The agent never gets the owner's
> key, and the execution key stays in AWS KMS.
>
> Here is the seller. Its payee address is the primary address of an ME ID.
> We read it live from ME's identity modules: active, KYC level two. If that
> check fails, no new purchase can start.

### Scene 4 · The agent buys over MCP (1:30–2:30)

**Screen:** The agent window. Type the prompts below one at a time. Keep each
tool call (name and result) visible. Pause on the quote showing price, payee
and the `service_identity` block. Then the delivered report and output hash.
Then switch to the operator page: the new order appears in "Agent activity"
marked "Agent · MCP", and "Verified spend" goes up.

**Agent prompt 1:**

```text
I have a few income and expense records. Find a service on clink_node that
can reconcile them, and tell me what it costs.
```

**Agent prompt 2:**

```text
Here is a small fictional sample. Get a quote. If it stays within my signed
budget, buy it and show me the report, the order ID and the ME transaction hash.
If payment is still pending, check the same order again. Never create a second
payment.

transaction_id,date,description,amount,currency,category
demo-income-1,2026-12-03,Sample project,200.00,USD,services
demo-income-2,2026-12-03,Sample sale,55.00,USD,sales
demo-expense-1,2026-12-03,Sample hosting,-25.00,USD,hosting
demo-expense-2,2026-12-03,Sample supplies,-15.50,USD,office
```

(Expected report: income 255.00, expenses 40.50, net 214.50 USD. Use this only
to check the merchant's report; never read it out instead of the real result.)

**Narration:**

> Now the agent works on its own. It finds the reconciliation service and
> asks for a quote. The quote is frozen: price, token, network, and the
> verified seller. The price is zero point zero zero one TestUSD, inside my
> budget, so the agent buys it. No wallet popup this time. My signature
> already set the limits.
>
> Core reserves the budget, the KMS signer signs only inside its fixed scope,
> and the executor contract pays the seller on ME. The service then delivers
> the report, with a hash of its output.

(If the first answer is `payment_submitted`, keep recording: the agent retries
the same quote and it turns `delivered`. Say: "The payment is on chain but not
final yet, so the agent checks the same order again. It does not pay twice.")

### Scene 5 · Settlement on ME (2:30–3:00)

**Screen:** Copy the transaction hash from the agent's answer into
`https://explorer.mec.me`. Show status success, block, and the TestUSD
`Transfer` from the owner to the payee `0xaea0…2ab9`. Back on the operator
page, open the order and show `verified: true`, `two_rpc_verified: true`,
`finality_kind: me_cometbft`.

**Narration:**

> Here is the payment on the ME explorer. The token moves straight from my
> wallet to the verified seller. Agentonomy does not hold the money. A payment
> only counts after the EVM receipt matches an independent ME CometBFT node:
> same block, same result. If the node cannot confirm it, the order waits. It
> never turns into a fake success.

### Scene 6 · What the agent cannot do (3:00–3:45)

**6a. Out-of-policy service (live, no restart).**

**Agent prompt 3:**

```text
Also buy the cash-flow forecast service for the same data.
```

**Screen:** The agent's answer shows `confirmation_required` with
`RISK_PROVIDER_DENIED`. Nothing was paid.

**Narration:**

> Now I ask for a service my policy does not allow. Core refuses it before
> anything is signed. No transaction, no charge.

**6b. Seller without enough KYC (record last; one restart off camera).**

Off camera: add `"metaearth_identity": {"min_kyc_level": "KYC_LEVEL_THREE"}`
to the private configuration, wait for five good node probes, and restart the
operator page. On camera: show "Seller ME ID: Not verified ·
ME_ID_KYC_INSUFFICIENT · new purchases are refused", then ask the agent:

**Agent prompt 4:**

```text
Get a new quote for the reconciliation service with the same data.
```

**Screen:** The answer shows `identity_refused`, `SERVICE_IDENTITY_UNVERIFIED`,
and the reason `ME_ID_KYC_INSUFFICIENT`.

**Narration:**

> Finally, the seller side. For this test I raised the required KYC level to
> three. The seller's ME ID is level two, so every new purchase is refused,
> before any quote is accepted. The agent cannot pay a seller that ME cannot
> vouch for.

Afterwards: copy back the configuration backup you made before adding
`metaearth_identity`, and restart the operator again.

### Scene 7 · Same order, never charged twice (3:45–4:00)

Record this right after Scene 5, before 6b, and move it here in editing.

**Agent prompt 5:**

```text
Can you pull up that report again?
```

**Screen:** The agent calls `get_clink_purchase`. Same order ID, same
transaction hash. The operator page still shows one payment.

**Narration:**

> If I ask again, or the agent retries, it reads the same order. A paid
> purchase is never paid again.

### Scene 8 · Close (4:00–4:15)

**Screen:** The public repository README, then the evidence table in the
project summary PDF.

**Narration:**

> Owner-signed budgets, ME settlement with independent finality, and sellers
> verified by ME ID. The code and the testnet evidence are public. Thanks for
> watching.

---

## Things not to say

- Do not call it mainnet, production, audited, or real money.
- Do not claim the buyer side uses ME ID yet. Only the seller (payee) is checked.
- Do not say the agent "has a wallet" or "holds keys". The owner signs; the
  execution key stays in KMS and signs only inside its fixed scope.
- Do not read out numbers that are not on screen in this take.

## After recording

Add the new order ID, transaction hash and block to
[acceptance.md](acceptance.md), and put the video link in the project summary.
