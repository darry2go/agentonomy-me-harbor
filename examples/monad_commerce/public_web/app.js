(() => {
  "use strict";

  const TOKEN_DECIMALS = 6;
  const SUPPLY_ATOMIC = 1000000;
  const PER_PAYMENT_ATOMIC = 500000;
  const GRANT_DURATION_SECONDS = 86460;
  // PublicCanary._wallet_transaction fixes owner approval/revoke gas at
  // 100,000; accept lower values but reject drift above that server ceiling.
  const MAX_TX_GAS = 100000n;
  const MAX_GAS_PRICE_WEI = 500000000000n;
  const EIP712_DOMAIN_NAME = "Agentonomy Budget Executor";
  const EIP712_DOMAIN_VERSION = "1";
  const APPROVE_SELECTOR = "095ea7b3";
  const REVOKE_SELECTOR = "b75c7dc6";
  // The page follows the chain the operator server is configured for; anything
  // else is refused. ME's only public EVM RPC is plain HTTP; Core trusts its
  // settlement only after an independent HTTPS CometBFT node agrees.
  const NETWORKS = {
    10143: {
      label: "Monad Testnet",
      explorerTx: "https://testnet.monadexplorer.com/tx/",
      params: {
        chainId: "0x279f",
        chainName: "Monad Testnet",
        nativeCurrency: {name: "MON", symbol: "MON", decimals: 18},
        rpcUrls: ["https://testnet-rpc.monad.xyz"],
        blockExplorerUrls: ["https://testnet.monadexplorer.com"],
      },
    },
    400: {
      label: "ME Testnet",
      explorerTx: "https://www.explorer-testnet.me/en-US/transactions/",
      params: {
        chainId: "0x190",
        chainName: "ME Testnet",
        nativeCurrency: {name: "MEC", symbol: "MEC", decimals: 18},
        rpcUrls: ["http://118.175.0.249:8545"],
        blockExplorerUrls: ["https://www.explorer-testnet.me"],
      },
    },
  };

  // Display text only. English is the default; ?lang=zh switches to Chinese.
  // Nothing is stored in the browser; the choice lives in the page URL.
  const MESSAGES = {
    en: {
      title: "Agentonomy · Testnet wallet authorization",
      network_loading: "Loading network",
      eyebrow: "External wallet authorization · every step is an explicit click",
      hero_line1: "Your wallet,",
      hero_line2: "your budget boundary.",
      intro: "Use the injected OKX wallet to sign your identity, a business budget and a finite TestUSD allowance, then buy a CSV reconciliation report.",
      intro_note: "Public testnet (chain ID at top right) · TestUSD has six decimals · test assets have no monetary value. The OKX wallet does all signing; this page never asks for or stores wallet secrets or recovery phrases.",
      connect: "Connect OKX wallet",
      switch_network: "Switch / add testnet",
      wallet_help: "Open this localhost page in a browser with the OKX extension installed.",
      status_heading: "Deployment status",
      loading: "Loading",
      dt_wallet: "Wallet",
      dt_wallet_chain: "Wallet network",
      dt_mode: "Mode",
      dt_owner: "Configured owner",
      dt_terms: "Budget terms",
      not_connected: "Not connected",
      onboarding_heading: "Authorization steps",
      onboarding_note: "Current phase comes from Core",
      step_wallet: "1 · Verify wallet identity",
      step_grant: "2 · Sign business budget",
      step_budget: "3 · Bind on-chain budget",
      step_allowance: "4 · Approve 1.00 TestUSD",
      allowance_hash_label: "Existing allowance transaction hash (re-verification only)",
      allowance_verify: "Re-verify the same allowance transaction",
      allowance_none: "Not approved",
      allowance_pending: "Awaiting verification",
      allowance_verified: "Verified",
      work_heading: "CSV reconciliation report",
      csv_label: "Transactions",
      preview: "Get a quote",
      buy: "Buy",
      buy_price: "Buy · {price}",
      paying: "Paying…",
      service_price: "Fixed-price service · {price}",
      terms: "Total {total} · per payment {per_payment} · service {price} TestUSD",
      connecting: "Connecting to the local session…",
      result_heading: "Order and result",
      no_order: "No order yet",
      purchase_id_label: "Order ID (query the same order)",
      purchase_id_placeholder: "Shown after purchase",
      purchase_query: "Query this order",
      purchase_recover: "Recover delivery of the same order",
      recover_note: "If payment succeeded but delivery failed, only this order's delivery is recovered; you are never charged again.",
      result_placeholder: "The report appears after the payment is confirmed and delivered.",
      no_snapshot: "No order snapshot yet",
      revoke_heading: "Revoke authorization",
      revoke_sub: "Core and chain confirm separately",
      revoke_desc: "Revoking first records the business state in Core, then the wallet sends the executor's revoke transaction. It shows as complete only after both are confirmed.",
      revoke_prepare: "Prepare revoke (Core first)",
      revoke_chain: "Send on-chain revoke",
      revoke_verify: "Re-verify on-chain revoke",
      revoke_hash_label: "Existing on-chain revoke hash (re-verification only)",
      dt_core_state: "Core status",
      dt_chain_state: "On-chain status",
      core_revoked: "Core revoked",
      core_not_revoked: "Core not revoked",
      core_pending: "Core status pending",
      chain_revoked: "On-chain revoke confirmed",
      chain_pending: "On-chain revoke pending",
      footer: "This is a real wallet authorization flow on a public testnet; TestUSD has no monetary value. Every signature and transaction requires an explicit click; a wallet rejection, account change or network change never continues to the next step automatically.",
      lang_switch: "中文",
      target_network: "the target testnet",
      settled_note: "; the report carries a historical environment label, the verified {network} receipt is authoritative",
      settled: "Payment verified · {network} {id} · {price} · payment transaction {hash}{note}",
      err_cancelled: "Cancelled by the user; the current step is unchanged.",
      err_add_network: "{network} is not in the wallet yet; click “Switch / add testnet”.",
      err_not_found: "Record not found; keep the original order reference and retry.",
      err_confirming: "The on-chain state is still confirming; retry the same verification shortly.",
      err_generic: "The action did not complete; check the wallet connection and current phase, then retry.",
      wallet_changed: "The wallet account or network changed; pending steps were cleared.",
      no_wallet: "No OKX wallet detected. Open this localhost page in a browser with the OKX extension installed.",
      wallet_connected: "Wallet connected. Complete the authorization one phase at a time.",
      wallet_mismatch: "The wallet account or network does not match the configured {network}.",
      network_switched: "Network switched; reconnect the wallet to continue.",
      wallet_verified: "Wallet identity verified.",
      grant_verified: "Business budget authorization verified.",
      budget_bound: "On-chain budget authorization bound.",
      allowance_unavailable: "Allowance status is unavailable; the original transaction hash is kept, retry the verification.",
      allowance_retry: "The allowance transaction still awaits on-chain verification; the original hash is kept, retry the same verification.",
      allowance_rejected: "Allowance evidence rejected; enter the correct transaction hash and verify again. Nothing is resent automatically.",
      allowance_ok: "1.00 TestUSD allowance independently verified.",
      allowance_sent: "Allowance transaction sent and awaiting on-chain verification; retrying uses the same hash and never sends again.",
      quote_fixed: "Quote fixed. After you buy, only this same order is ever recovered; you are never charged twice.",
      query_or_recover: "Query or recover the current order.",
      reconcile_timeout: "The payment is not final yet; click “Recover delivery of the same order” later. It only re-checks the original payment and never charges again.",
      delivered: "Report delivered. Querying the same order again never charges again.",
      payment_onchain: "Payment is on chain: {hash}. Waiting for EVM and CometBFT to agree on finality; the same order is then delivered automatically, with no new payment.",
      paid_retrying: "Payment confirmed; retrying delivery of the same order automatically, with no new charge.",
      order_processing: "The order is still processing; query or recover the same order, do not create a new payment.",
      paying_progress: "Paying: Core checks the budget, KMS signs and the relayer broadcasts the transaction…",
      recovered: "The original order's report was delivered; no new charge.",
      revoke_core_hash: "Core revoked; the original on-chain revoke hash can still be verified independently.",
      revoke_core_prepared: "Core processed the revoke first; send the on-chain revoke, then verify it independently.",
      revoke_core_done: "Core revoke processed; there is no on-chain transaction to send.",
      revoke_unavailable: "On-chain revoke status is unavailable; the original transaction hash is kept, retry the verification.",
      revoke_retry: "Core revoked; the chain still awaits verification. The original hash is kept, retry the same verification.",
      revoke_rejected: "On-chain revoke evidence rejected; enter the correct transaction hash and verify again.",
      revoke_both: "Core and on-chain revokes are both independently confirmed.",
      revoke_pending_chain: "Core revoked; the chain still awaits verification, retry the same transaction.",
      ready_prompt: "Connect the configured OKX owner wallet; every signature and transaction needs an explicit click.",
    },
    zh: {
      title: "Agentonomy · 测试网钱包授权",
      network_loading: "读取网络中",
      eyebrow: "外部钱包授权 · 明确点击每一步",
      hero_line1: "你的钱包，",
      hero_line2: "你的预算边界。",
      intro: "使用 OKX 注入钱包签名身份、业务预算和有限的 TestUSD allowance，再购买一份 CSV 对账报告。",
      intro_note: "公共测试网（链 ID 见右上角）· TestUSD 六位精度 · 测试资产无货币价值 (no monetary value)。签名由 OKX 钱包完成；页面不会索要或保存私钥、助记词。",
      connect: "连接 OKX 钱包",
      switch_network: "切换／添加测试网",
      wallet_help: "请使用安装 OKX 扩展的浏览器打开此 localhost 页面。",
      status_heading: "部署状态",
      loading: "读取中",
      dt_wallet: "钱包",
      dt_wallet_chain: "钱包网络",
      dt_mode: "模式",
      dt_owner: "配置 owner",
      dt_terms: "预算条款",
      not_connected: "未连接",
      onboarding_heading: "授权步骤",
      onboarding_note: "当前阶段由 Core 返回",
      step_wallet: "1 · 验证钱包身份",
      step_grant: "2 · 签署业务预算",
      step_budget: "3 · 绑定链上预算",
      step_allowance: "4 · 授权 1.00 TestUSD",
      allowance_hash_label: "已有 allowance 交易哈希（仅用于重试复验）",
      allowance_verify: "复验同一 allowance 交易",
      allowance_none: "未授权",
      allowance_pending: "等待复验",
      allowance_verified: "已复验",
      work_heading: "CSV 对账报告",
      csv_label: "交易记录",
      preview: "查看本次报价",
      buy: "确认购买",
      buy_price: "确认购买 · {price}",
      paying: "支付中…",
      service_price: "固定服务 · {price}",
      terms: "总额 {total} · 单笔 {per_payment} · 服务 {price} TestUSD",
      connecting: "正在连接本地会话……",
      result_heading: "订单与结果",
      no_order: "尚未创建订单",
      purchase_id_label: "订单 ID（查询同一订单）",
      purchase_id_placeholder: "购买后显示",
      purchase_query: "查询当前订单",
      purchase_recover: "恢复同一订单交付",
      recover_note: "已付款但交付失败时，只恢复这个订单的交付，不会再次扣款。",
      result_placeholder: "报告将在付款确认并交付后显示。",
      no_snapshot: "暂无订单快照",
      revoke_heading: "撤销授权",
      revoke_sub: "Core 与链上分别确认",
      revoke_desc: "撤销会先由 Core 记录业务状态，再由钱包发送 executor 的 revoke 交易。两边都确认后才显示完成。",
      revoke_prepare: "准备撤销（Core 先行）",
      revoke_chain: "发送链上撤销",
      revoke_verify: "复验链上撤销",
      revoke_hash_label: "已有链上撤销哈希（仅用于重试复验）",
      dt_core_state: "Core 状态",
      dt_chain_state: "链上状态",
      core_revoked: "Core 已撤销",
      core_not_revoked: "Core 未撤销",
      core_pending: "Core 状态待确认",
      chain_revoked: "链上撤销已确认",
      chain_pending: "链上撤销待确认",
      footer: "这是公共测试网上的真实钱包授权流程，TestUSD 没有货币价值。所有签名和交易均需明确点击；钱包拒绝、账户变化或网络变化不会自动继续下一步。",
      lang_switch: "English",
      target_network: "目标测试网",
      settled_note: "；报告含历史环境标签，实际付款以已复验的 {network} 回执为准",
      settled: "付款已复验 · {network} {id} · {price} · 付款交易 {hash}{note}",
      err_cancelled: "用户已取消，当前步骤未改变。",
      err_add_network: "钱包尚未添加 {network}，请点击“切换／添加网络”。",
      err_not_found: "当前记录不存在，请保留原订单引用后重试。",
      err_confirming: "链上状态仍在确认，请稍后重试相同验证。",
      err_generic: "操作未完成，请检查钱包连接和当前阶段后重试。",
      wallet_changed: "钱包账户或网络已改变，待确认步骤已清除。",
      no_wallet: "未检测到 OKX 钱包，请使用安装 OKX 扩展的浏览器打开此 localhost 页面。",
      wallet_connected: "钱包已连接。请按当前阶段逐步完成授权。",
      wallet_mismatch: "钱包账户或网络不符合当前 {network} 配置。",
      network_switched: "网络已切换，请重新连接钱包以继续。",
      wallet_verified: "钱包身份已验证。",
      grant_verified: "业务预算授权已验证。",
      budget_bound: "链上预算授权已绑定。",
      allowance_unavailable: "allowance 状态暂不可用；已保留原交易哈希，请重试复验。",
      allowance_retry: "allowance 交易仍待链上复验；已保留原交易哈希，请重试同一验证。",
      allowance_rejected: "allowance 证据已拒绝；请输入正确交易哈希后重新复验，不会自动重发。",
      allowance_ok: "1.00 TestUSD allowance 已独立复验。",
      allowance_sent: "allowance 交易已发送，等待链上复验；点击同一交易哈希重试，不会再次发送。",
      quote_fixed: "报价已固定。确认购买后，系统只会恢复同一订单，不会重复扣款。",
      query_or_recover: "请查询／恢复当前订单。",
      reconcile_timeout: "付款仍未完成最终确认；可稍后点击“恢复同一订单交付”，只会复验原付款，不会再次扣款。",
      delivered: "报告已交付。重复查询同一订单不会再次扣款。",
      payment_onchain: "付款已上链：{hash}。正在等待 EVM 与 CometBFT 共同确认，确认后自动交付同一订单，不会再次付款。",
      paid_retrying: "付款已确认，正在自动重试同一订单的交付，不会再次扣款。",
      order_processing: "订单仍在处理；请查询／恢复同一订单，不要创建新的付款。",
      paying_progress: "正在支付：Core 检查预算，KMS 签名并由 relayer 广播交易……",
      recovered: "原订单报告已恢复交付；不会再次扣款。",
      revoke_core_hash: "Core 已撤销；原链上撤销哈希可继续独立复验。",
      revoke_core_prepared: "Core 已先行处理撤销；点击链上撤销后再独立复验。",
      revoke_core_done: "Core 撤销已处理，暂无待发送的链上交易。",
      revoke_unavailable: "链上撤销状态暂不可用；已保留原交易哈希，请重试复验。",
      revoke_retry: "Core 已撤销；链上仍待复验，已保留原交易哈希，请重试同一验证。",
      revoke_rejected: "链上撤销证据已拒绝；请输入正确交易哈希后重新复验。",
      revoke_both: "Core 与链上撤销均已独立确认。",
      revoke_pending_chain: "Core 已撤销；链上仍待复验，请重试同一交易。",
      ready_prompt: "请连接配置的 OKX owner 钱包；所有签名和交易都需要明确点击。",
    },
  };

  function detectLanguage() {
    const search = typeof location !== "undefined" && location && typeof location.search === "string"
      ? location.search : "";
    const match = /(?:^\?|&)lang=([a-z]+)/.exec(search);
    return match && Object.prototype.hasOwnProperty.call(MESSAGES, match[1]) ? match[1] : "en";
  }

  const LANG = detectLanguage();

  function t(key, vars = {}) {
    const template = MESSAGES[LANG][key] ?? MESSAGES.en[key] ?? key;
    return template.replace(/\{(\w+)\}/g, (whole, name) => (name in vars ? String(vars[name]) : whole));
  }

  function applyStaticText() {
    if (typeof document === "undefined") return;
    if (document.documentElement) document.documentElement.lang = LANG === "zh" ? "zh-CN" : "en";
    document.title = t("title");
    if (typeof document.querySelectorAll === "function") {
      for (const node of document.querySelectorAll("[data-i18n]")) node.textContent = t(node.dataset.i18n);
      for (const node of document.querySelectorAll("[data-i18n-placeholder]")) {
        node.placeholder = t(node.dataset.i18nPlaceholder);
      }
    }
    // Price labels are dynamic; show the translated placeholder until status loads.
    text("service-price", t("service_price", {price: "— TestUSD"}));
    text("execute", t("buy_price", {price: "— TestUSD"}));
    const toggle = document.getElementById("lang-switch");
    if (toggle) {
      toggle.textContent = t("lang_switch");
      toggle.href = LANG === "zh" ? "?lang=en" : "?lang=zh";
    }
  }

  const state = {
    status: null,
    phase: "wallet",
    provider: null,
    providerBound: false,
    connected: false,
    account: null,
    chainId: null,
    sessionPromise: null,
    initPromise: null,
    allowanceTxHash: null,
    allowanceVerificationPending: false,
    allowanceVerified: false,
    allowanceRejectedTxHash: null,
    allowanceTransaction: null,
    previewId: null,
    idempotencyKey: null,
    purchaseId: null,
    purchaseState: null,
    purchaseSettlement: null,
    purchaseServiceMode: null,
    purchasePendingTxHash: null,
    paying: false,
    reconcileTimer: null,
    reconcileAttempts: 0,
    coreRevoked: false,
    revokePrepared: false,
    revokeTransaction: null,
    revokeTxHash: null,
    revokeRejectedTxHash: null,
    chainRevoked: false,
    busy: false,
    message: t("connecting"),
  };

  const $ = (id) => document.getElementById(id);

  function text(id, value) {
    const node = $(id);
    if (node) node.textContent = value == null ? "—" : String(value);
  }

  function normalizeAddress(value) {
    return typeof value === "string" && /^0x[0-9a-fA-F]{40}$/.test(value)
      ? value.toLowerCase()
      : null;
  }

  function parseChainId(value) {
    if (typeof value === "number" && Number.isInteger(value) && value >= 0) return value;
    if (typeof value === "string" && /^0x[0-9a-fA-F]+$/.test(value)) return Number.parseInt(value, 16);
    if (typeof value === "string" && /^[0-9]+$/.test(value)) return Number.parseInt(value, 10);
    return null;
  }
  function networkFor(chainId) {
    const id = parseChainId(chainId);
    if (!Object.prototype.hasOwnProperty.call(NETWORKS, id)) throw new Error("unsupported chain");
    return {id, hex: NETWORKS[id].params.chainId, ...NETWORKS[id]};
  }

  function activeNetwork() {
    return networkFor(statusData().chain_id);
  }

  function networkLabel() {
    try { return activeNetwork().label; } catch (_) { return t("target_network"); }
  }


  function quantity(value, field) {
    if (typeof value !== "string" || !/^0x(?:0|[1-9a-fA-F][0-9a-fA-F]*)$/.test(value)) {
      throw new Error(`${field} invalid`);
    }
    const parsed = BigInt(value);
    if (parsed <= 0n) throw new Error(`${field} invalid`);
    return value.toLowerCase();
  }

  function hash(value) {
    return typeof value === "string" && /^0x[0-9a-fA-F]{64}$/.test(value) ? value.toLowerCase() : null;
  }

  // A paid order is reconciled automatically only in the states the server's
  // recovery accepts; recovery re-checks the original payment and never pays again.
  const RECONCILE_STATES = ["payment_submitted", "paid_but_undelivered"];
  const RECONCILE_DELAY_MS = 15000;
  const RECONCILE_MAX_ATTEMPTS = 40;

  function servicePrice() {
    const terms = state.status && state.status.terms;
    const price = terms && field(terms, "price");
    return typeof price === "string" && /^\d+(\.\d+)?$/.test(price) ? price : null;
  }

  function servicePriceAtomic() {
    const price = servicePrice();
    if (!price) return null;
    const [whole, fraction = ""] = price.split(".");
    if (fraction.length > TOKEN_DECIMALS) return null;
    return (BigInt(whole) * 10n ** BigInt(TOKEN_DECIMALS)
      + BigInt(fraction.padEnd(TOKEN_DECIMALS, "0"))).toString();
  }

  function priceLabel() {
    return `${servicePrice() || "—"} TestUSD`;
  }

  function verifiedPurchaseSettlement(value) {
    if (!value || typeof value !== "object") return null;
    const transactionHash = hash(value.transaction_hash);
    const expectedAmount = servicePriceAtomic();
    const expectedToken = normalizeAddress(state.status && state.status.token);
    if (
      !transactionHash ||
      value.verified !== true ||
      value.status !== "verified" ||
      !state.status ||
      parseChainId(value.chain_id) !== parseChainId(state.status.chain_id) ||
      value.receipt_status !== 1 ||
      value.two_rpc_verified !== true ||
      !expectedAmount ||
      String(value.amount_atomic) !== expectedAmount ||
      !expectedToken ||
      normalizeAddress(value.token) !== expectedToken
    ) return null;
    return {transaction_hash: transactionHash};
  }

  function purchaseSettlementSummary() {
    if (!state.purchaseSettlement) return null;
    const note = state.purchaseServiceMode === "local_anvil"
      ? t("settled_note", {network: networkLabel()})
      : "";
    const network = activeNetwork();
    return t("settled", {network: network.label, id: network.id, price: priceLabel(),
      hash: state.purchaseSettlement.transaction_hash, note});
  }

  function provider() {
    if (state.provider) return state.provider;
    if (typeof window !== "undefined" && window.okxwallet) return window.okxwallet;
    if (typeof globalThis !== "undefined" && globalThis.okxwallet) return globalThis.okxwallet;
    return null;
  }

  function friendlyError(error) {
    if (error && error.code === 4001) return t("err_cancelled");
    if (error && error.code === 4902) return t("err_add_network", {network: networkLabel()});
    if (error && error.status === 404) return t("err_not_found");
    if (error && error.status === 409) return t("err_confirming");
    return t("err_generic");
  }

  function setMessage(value) {
    state.message = value;
    text("message", value);
  }

  async function request(path, method = "GET", body) {
    const options = {method, credentials: "same-origin"};
    if (body !== undefined) {
      options.headers = {"Content-Type": "application/json"};
      options.body = JSON.stringify(body);
    }
    const response = await fetch(path, options);
    let payload = null;
    try {
      payload = await response.json();
    } catch (_) {
      payload = null;
    }
    if (!response.ok) {
      const error = new Error("request failed");
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  async function ensureSession() {
    if (!state.sessionPromise) state.sessionPromise = request("/api/session", "POST", {});
    return state.sessionPromise;
  }

  function statusData() {
    if (!state.status) throw new Error("status unavailable");
    return state.status;
  }

  async function refreshStatus() {
    const current = await request("/api/status");
    if (!current || typeof current !== "object") throw new Error("status unavailable");
    state.status = current;
    state.phase = current.onboarding && current.onboarding.phase
      ? current.onboarding.phase
      : "wallet";
    hydrateWalletOperations(current);
    render();
    return current;
  }

  function hydrateWalletOperations(current) {
    const operations = current && current.wallet_operations;
    if (!operations || typeof operations !== "object") return;

    const approval = operations.approval;
    if (approval && typeof approval === "object") {
      const rejected = approval.status === "rejected";
      const txHash = hash(approval.transaction_hash);
      const rejectedHash = hash(approval.rejected_transaction_hash);
      const allowanceInput = $("allowance-hash");
      const activeHash = state.allowanceTxHash || hash(allowanceInput && allowanceInput.value);
      state.allowanceRejectedTxHash = rejectedHash;
      if (rejected) {
        // A conclusively rejected candidate is no longer an active operation.
        // Keep unknown/pending candidates immutable, but let the user enter a
        // corrected hash after the server has reset a rejected record.
        if (!activeHash || rejectedHash === activeHash) {
          state.allowanceTxHash = null;
          state.allowanceVerificationPending = false;
          state.allowanceVerified = false;
          state.allowanceTransaction = null;
          if (allowanceInput) allowanceInput.value = "";
        } else {
          // A stale rejected journal entry cannot override a different local
          // hash whose verification request may not have reached the server.
          state.allowanceTxHash = activeHash;
          state.allowanceVerificationPending = true;
          state.allowanceVerified = false;
        }
      } else if (txHash) {
        state.allowanceTxHash = txHash;
        state.allowanceVerificationPending = approval.verified !== true;
        state.allowanceVerified = approval.verified === true || approval.status === "verified";
      }
    }

    const revocation = operations.revocation;
    if (revocation && typeof revocation === "object") {
      const rejected = revocation.status === "rejected";
      const txHash = hash(revocation.transaction_hash);
      const rejectedHash = hash(revocation.rejected_transaction_hash);
      const revokeInput = $("revoke-hash");
      const activeHash = state.revokeTxHash || hash(revokeInput && revokeInput.value);
      state.revokeRejectedTxHash = rejectedHash;
      if (revocation.core_revoked === true) state.coreRevoked = true;
      if (rejected) {
        if (!activeHash || rejectedHash === activeHash) {
          state.revokeTxHash = null;
          state.revokeTransaction = null;
          state.revokePrepared = false;
          state.chainRevoked = false;
          if (revokeInput) revokeInput.value = "";
        } else {
          state.revokeTxHash = activeHash;
          state.chainRevoked = false;
        }
      } else if (txHash) {
        state.revokeTxHash = txHash;
        state.revokePrepared = true;
        state.chainRevoked = revocation.verified === true
          || revocation.chain_revoked === true
          || revocation.status === "verified";
      }
    }

    const onboarding = current.onboarding;
    if (onboarding && (onboarding.phase === "revoked" || onboarding.grant_status === "revoked")) {
      state.coreRevoked = true;
    }
  }

  function clearPendingUi(message = t("wallet_changed")) {
    state.connected = false;
    state.account = null;
    state.chainId = null;
    // A wallet event invalidates authorization for new signing, but it must
    // never erase a hash returned by a transaction that may already be on-chain.
    state.allowanceTransaction = null;
    state.revokeTransaction = null;
    // A prepared revoke transaction is tied to the wallet state used to
    // prepare it.  If no hash was broadcast yet, require an explicit prepare
    // after reconnecting; a known hash remains a verification-only recovery.
    if (!state.revokeTxHash) state.revokePrepared = false;
    const allowanceHash = $("allowance-hash");
    if (allowanceHash && state.allowanceTxHash) allowanceHash.value = state.allowanceTxHash;
    const revokeHash = $("revoke-hash");
    if (revokeHash && state.revokeTxHash) revokeHash.value = state.revokeTxHash;
    setMessage(message);
    render();
  }

  function bindProvider(candidate) {
    if (!candidate || state.providerBound && state.provider === candidate) return candidate;
    state.provider = candidate;
    if (typeof candidate.on === "function") {
      candidate.on("accountsChanged", () => clearPendingUi());
      candidate.on("chainChanged", () => clearPendingUi());
    }
    state.providerBound = true;
    return candidate;
  }

  async function providerRequest(method, params = []) {
    const candidate = bindProvider(provider());
    if (!candidate || typeof candidate.request !== "function") {
      throw new Error("wallet unavailable");
    }
    return candidate.request({method, params});
  }

  async function ensureWalletReady({requestAccounts = false} = {}) {
    const configuredOwner = normalizeAddress(statusData().owner);
    if (!configuredOwner) throw new Error("configured owner unavailable");
    const accounts = await providerRequest(requestAccounts ? "eth_requestAccounts" : "eth_accounts");
    const connected = Array.isArray(accounts) && accounts.length > 0 ? normalizeAddress(accounts[0]) : null;
    if (!connected || connected !== configuredOwner) {
      state.connected = false;
      state.account = connected;
      throw new Error("wrong wallet");
    }
    const network = activeNetwork();
    const chain = await providerRequest("eth_chainId");
    if (parseChainId(chain) !== network.id) {
      state.connected = false;
      state.account = connected;
      state.chainId = chain;
      throw new Error("wrong chain");
    }
    state.connected = true;
    state.account = connected;
    state.chainId = network.hex;
    render();
    return {owner: configuredOwner, chainId: network.id};
  }

  async function connect() {
    try {
      await refreshStatus();
      const candidate = bindProvider(provider());
      if (!candidate) {
        setMessage(t("no_wallet"));
        return false;
      }
      await ensureWalletReady({requestAccounts: true});
      setMessage(t("wallet_connected"));
      render();
      return true;
    } catch (error) {
      state.connected = false;
      setMessage(error && error.code === 4001 ? t("err_cancelled") : t("wallet_mismatch", {network: networkLabel()}));
      render();
      return false;
    }
  }

  async function switchNetwork() {
    try {
      bindProvider(provider());
      if (!state.status) await refreshStatus();
      const network = activeNetwork();
      try {
        await providerRequest("wallet_switchEthereumChain", [{chainId: network.hex}]);
      } catch (error) {
        if (!error || error.code !== 4902) throw error;
        await providerRequest("wallet_addEthereumChain", [network.params]);
      }
      setMessage(t("network_switched"));
      state.connected = false;
      render();
      return true;
    } catch (error) {
      setMessage(friendlyError(error));
      render();
      return false;
    }
  }

  function utf8Hex(value) {
    if (typeof value !== "string") throw new Error("message invalid");
    const bytes = new TextEncoder().encode(value);
    return `0x${Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
  }

  async function run(action) {
    if (state.busy) return null;
    state.busy = true;
    render();
    try {
      const result = await action();
      render();
      return result;
    } catch (error) {
      setMessage(friendlyError(error));
      render();
      return null;
    } finally {
      state.busy = false;
      render();
    }
  }

  async function verifyWallet() {
    return run(async () => {
      const first = await ensureWalletReady();
      const challenge = await request("/api/wallet/challenge", "POST", {});
      if (!challenge || typeof challenge.message_to_sign !== "string") throw new Error("challenge invalid");
      const current = await ensureWalletReady();
      const signature = await providerRequest("personal_sign", [utf8Hex(challenge.message_to_sign), current.owner]);
      await ensureWalletReady();
      await request("/api/wallet/verify", "POST", {signature});
      await refreshStatus();
      setMessage(t("wallet_verified"));
      return first;
    });
  }

  async function verifyGrant() {
    return run(async () => {
      await ensureWalletReady();
      const challenge = await request("/api/grant/challenge", "POST", {});
      if (!challenge || typeof challenge.message_to_sign !== "string") throw new Error("challenge invalid");
      const current = await ensureWalletReady();
      const signature = await providerRequest("personal_sign", [utf8Hex(challenge.message_to_sign), current.owner]);
      await ensureWalletReady();
      await request("/api/grant/verify", "POST", {signature});
      await refreshStatus();
      setMessage(t("grant_verified"));
    });
  }

  function field(object, ...names) {
    if (!object || typeof object !== "object") return undefined;
    for (const name of names) if (Object.prototype.hasOwnProperty.call(object, name)) return object[name];
    return undefined;
  }

  function exactKeys(value, keys) {
    return !!value && typeof value === "object"
      && !Array.isArray(value)
      && Object.keys(value).sort().join("\u0000") === keys.slice().sort().join("\u0000");
  }

  function bytes32(value, name) {
    if (typeof value !== "string" || !/^0x[0-9a-fA-F]{64}$/.test(value)
        || /^0x0{64}$/.test(value.toLowerCase())) throw new Error(`${name} invalid`);
    return value.toLowerCase();
  }

  function uintValue(value, name) {
    if (typeof value === "number") {
      if (!Number.isSafeInteger(value) || value < 0) throw new Error(`${name} invalid`);
      return BigInt(value);
    }
    if (typeof value !== "string" || !/^(?:0|[1-9][0-9]*)$/.test(value)) {
      throw new Error(`${name} invalid`);
    }
    return BigInt(value);
  }

  function sameTypedSchema(actual, expected, name) {
    if (!Array.isArray(actual) || actual.length !== expected.length) throw new Error(`${name} invalid`);
    for (let index = 0; index < expected.length; index += 1) {
      const item = actual[index];
      const target = expected[index];
      if (!item || typeof item !== "object" || !exactKeys(item, ["name", "type"])
          || item.name !== target.name || item.type !== target.type) throw new Error(`${name} invalid`);
    }
  }

  function timestampSeconds(value, name) {
    if (typeof value !== "string") throw new Error(`${name} invalid`);
    const milliseconds = Date.parse(value);
    if (!Number.isFinite(milliseconds)) throw new Error(`${name} invalid`);
    return BigInt(Math.floor(milliseconds / 1000));
  }

  function validateTypedData(payload, expected) {
    const typed = payload && payload.typed_data ? payload.typed_data : payload;
    if (!typed || !exactKeys(typed, ["types", "primaryType", "domain", "message"])) {
      throw new Error("typed data invalid");
    }
    const types = typed.types;
    const domain = typed.domain;
    const message = typed.message;
    if (!exactKeys(types, ["EIP712Domain", "SpendGrant"]) || !exactKeys(domain, ["name", "version", "chainId", "verifyingContract"])) {
      throw new Error("typed schema invalid");
    }
    if (typed.primaryType !== "SpendGrant") throw new Error("typed primary type invalid");
    sameTypedSchema(types.EIP712Domain, [
      {name: "name", type: "string"},
      {name: "version", type: "string"},
      {name: "chainId", type: "uint256"},
      {name: "verifyingContract", type: "address"},
    ], "typed domain schema");
    sameTypedSchema(types.SpendGrant, [
      {name: "grantId", type: "bytes32"},
      {name: "owner", type: "address"},
      {name: "agentScope", type: "bytes32"},
      {name: "token", type: "address"},
      {name: "payee", type: "address"},
      {name: "maxPerPayment", type: "uint256"},
      {name: "maxTotal", type: "uint256"},
      {name: "validAfter", type: "uint256"},
      {name: "validUntil", type: "uint256"},
      {name: "executionSigner", type: "address"},
    ], "typed grant schema");
    if (!exactKeys(message, ["grantId", "owner", "agentScope", "token", "payee", "maxPerPayment", "maxTotal", "validAfter", "validUntil", "executionSigner"])) {
      throw new Error("typed message schema invalid");
    }
    if (payload && payload.digest !== undefined
        && (!hash(payload.digest) || /^0x0{64}$/.test(String(payload.digest).toLowerCase()))) {
      throw new Error("typed digest invalid");
    }
    const expectedOwner = normalizeAddress(expected.owner);
    const expectedExecutor = normalizeAddress(expected.executor);
    const expectedToken = normalizeAddress(expected.token);
    const expectedPayee = normalizeAddress(expected.payee);
    const expectedExecutionSigner = normalizeAddress(
      field(expected, "execution_signer") || field(expected.onboarding, "execution_signer"),
    );
    if (!expectedOwner || !expectedExecutor || !expectedToken || !expectedPayee || !expectedExecutionSigner) {
      throw new Error("typed configuration invalid");
    }
    if (domain.name !== EIP712_DOMAIN_NAME || domain.version !== EIP712_DOMAIN_VERSION
        || parseChainId(domain.chainId) !== networkFor(expected.chain_id).id) throw new Error("typed domain invalid");
    if (normalizeAddress(domain.verifyingContract) !== expectedExecutor) {
      throw new Error("typed executor invalid");
    }
    if (bytes32(message.grantId, "typed grant id") === null) throw new Error("typed grant id invalid");
    if (normalizeAddress(message.owner) !== expectedOwner) throw new Error("typed owner invalid");
    if (bytes32(message.agentScope, "typed agent scope") === null) throw new Error("typed agent scope invalid");
    if (normalizeAddress(message.token) !== expectedToken) throw new Error("typed token invalid");
    if (normalizeAddress(message.payee) !== expectedPayee) throw new Error("typed payee invalid");
    if (normalizeAddress(message.executionSigner) !== expectedExecutionSigner) throw new Error("typed execution signer invalid");
    if (uintValue(message.maxTotal, "typed total") !== BigInt(SUPPLY_ATOMIC)) throw new Error("typed total invalid");
    if (uintValue(message.maxPerPayment, "typed payment") !== BigInt(PER_PAYMENT_ATOMIC)) throw new Error("typed payment invalid");
    const validAfter = uintValue(message.validAfter, "typed validAfter");
    const validUntil = uintValue(message.validUntil, "typed validUntil");
    if (validUntil <= validAfter || validUntil - validAfter !== BigInt(GRANT_DURATION_SECONDS)) {
      throw new Error("typed duration invalid");
    }
    const onboarding = expected.onboarding || {};
    if (field(onboarding, "grant_starts_at") !== undefined
        && validAfter !== timestampSeconds(onboarding.grant_starts_at, "typed grant start")) {
      throw new Error("typed start invalid");
    }
    if (field(onboarding, "grant_expires_at") !== undefined
        && validUntil !== timestampSeconds(onboarding.grant_expires_at, "typed grant expiry")) {
      throw new Error("typed expiry invalid");
    }
    if (payload && payload.typed_data && !payload.grant) throw new Error("typed grant missing");
    if (payload && payload.grant) {
      const grant = payload.grant;
      if (!exactKeys(grant, ["grantId", "owner", "agentScope", "token", "payee", "maxPerPayment", "maxTotal", "validAfter", "validUntil", "executionSigner"])) {
        throw new Error("grant schema invalid");
      }
      if (bytes32(grant.grantId, "grant id") !== bytes32(message.grantId, "typed grant id")
          || normalizeAddress(grant.owner) !== normalizeAddress(message.owner)
          || bytes32(grant.agentScope, "agent scope") !== bytes32(message.agentScope, "typed agent scope")
          || normalizeAddress(grant.token) !== normalizeAddress(message.token)
          || normalizeAddress(grant.payee) !== normalizeAddress(message.payee)
          || uintValue(grant.maxTotal, "grant total") !== uintValue(message.maxTotal, "typed total")
          || uintValue(grant.maxPerPayment, "grant payment") !== uintValue(message.maxPerPayment, "typed payment")
          || uintValue(grant.validAfter, "grant validAfter") !== validAfter
          || uintValue(grant.validUntil, "grant validUntil") !== validUntil
          || normalizeAddress(grant.executionSigner) !== normalizeAddress(message.executionSigner)) {
        throw new Error("grant binding invalid");
      }
    }
    return true;
  }

  async function bindBudget() {
    return run(async () => {
      const expected = statusData();
      const payload = await request("/api/budget/payload");
      validateTypedData(payload, expected);
      const current = await ensureWalletReady();
      const signature = await providerRequest("eth_signTypedData_v4", [current.owner, JSON.stringify(payload.typed_data)]);
      await ensureWalletReady();
      await request("/api/budget/bind", "POST", {signature});
      await refreshStatus();
      setMessage(t("budget_bound"));
    });
  }

  function approvalData(executor) {
    const normalized = normalizeAddress(executor);
    if (!normalized) throw new Error("executor invalid");
    return `0x${APPROVE_SELECTOR}${normalized.slice(2).padStart(64, "0")}${SUPPLY_ATOMIC.toString(16).padStart(64, "0")}`;
  }

  function boundedQuantity(value, name, maximum) {
    const normalized = quantity(value, name);
    if (BigInt(normalized) > maximum) throw new Error(`${name} exceeds configured ceiling`);
    return normalized;
  }

  function validateAllowanceTransaction(payload, expected) {
    const tx = payload && payload.transaction;
    if (!tx || typeof tx !== "object") throw new Error("allowance transaction invalid");
    if (!exactKeys(tx, ["from", "to", "value", "data", "chainId", "gas", "gasPrice"])) {
      throw new Error("allowance transaction schema invalid");
    }
    const expectedOwner = normalizeAddress(expected.owner);
    const expectedToken = normalizeAddress(expected.token);
    if (!expectedOwner || !expectedToken || !normalizeAddress(expected.executor)) throw new Error("allowance configuration invalid");
    if (normalizeAddress(tx.from) !== expectedOwner) throw new Error("allowance owner invalid");
    if (normalizeAddress(tx.to) !== expectedToken) throw new Error("allowance token invalid");
    const network = networkFor(expected.chain_id);
    if (parseChainId(tx.chainId) !== network.id) throw new Error("allowance chain invalid");
    if (typeof tx.value !== "string" || !/^0x0$/.test(tx.value.toLowerCase())) throw new Error("allowance value invalid");
    if (typeof tx.data !== "string" || tx.data.toLowerCase() !== approvalData(expected.executor)) throw new Error("allowance data invalid");
    const gas = boundedQuantity(tx.gas, "gas", MAX_TX_GAS);
    const gasPrice = boundedQuantity(tx.gasPrice, "gasPrice", MAX_GAS_PRICE_WEI);
    return {
      from: expectedOwner,
      to: expectedToken,
      value: "0x0",
      data: approvalData(expected.executor),
      chainId: network.hex,
      gas,
      gasPrice,
    };
  }

  async function verifyAllowanceAction(hashValue = state.allowanceTxHash) {
      const txHash = hash(hashValue || $("allowance-hash") && $("allowance-hash").value);
      if (!txHash) throw new Error("allowance hash invalid");
      state.allowanceTxHash = txHash;
      state.allowanceVerificationPending = true;
      state.allowanceVerified = false;
      render();
      let result;
      try {
        result = await request("/api/allowance/verify", "POST", {transaction_hash: txHash});
      } catch (error) {
        if (!error || error.status !== 409) throw error;
        try {
          await refreshStatus();
        } catch (_) {
          // A failed status read cannot prove that the candidate is invalid.
          // Keep its hash and let the user retry the same verification.
          state.allowanceTxHash = txHash;
          state.allowanceVerificationPending = true;
          setMessage(t("allowance_unavailable"));
          render();
          return null;
        }
        if (state.allowanceTxHash) {
          state.allowanceVerificationPending = true;
          setMessage(t("allowance_retry"));
        } else {
          state.allowanceVerificationPending = false;
          setMessage(t("allowance_rejected"));
        }
        render();
        return null;
      }
      const verified = !!(result && (result.verified === true || result.status === "verified"));
      state.allowanceVerified = verified;
      const rejected = !!(result && result.status === "rejected");
      state.allowanceVerificationPending = !verified && !rejected;
      if (verified) {
        await refreshStatus();
        setMessage(t("allowance_ok"));
      } else if (rejected) {
        state.allowanceRejectedTxHash = hash(result.rejected_transaction_hash) || txHash;
        state.allowanceTxHash = null;
        state.allowanceTransaction = null;
        const input = $("allowance-hash");
        if (input) input.value = "";
        setMessage(t("allowance_rejected"));
      } else {
        setMessage(t("allowance_sent"));
      }
      return result;
  }

  async function verifyAllowance(hashValue = state.allowanceTxHash) {
    return run(() => verifyAllowanceAction(hashValue));
  }

  async function approveAllowance() {
    return run(async () => {
      if (state.allowanceTxHash && state.allowanceVerificationPending) return verifyAllowanceAction(state.allowanceTxHash);
      const expected = statusData();
      const payload = await request("/api/allowance/transaction");
      const transaction = validateAllowanceTransaction(payload, expected);
      state.allowanceTransaction = transaction;
      await ensureWalletReady();
      const txHash = hash(await providerRequest("eth_sendTransaction", [transaction]));
      if (!txHash) throw new Error("allowance hash invalid");
      state.allowanceTxHash = txHash;
      state.allowanceVerificationPending = true;
      state.allowanceVerified = false;
      const hashInput = $("allowance-hash");
      if (hashInput) hashInput.value = txHash;
      addTxLink("tx-links", txHash);
      render();
      const result = await verifyAllowanceAction(txHash);
      // Retain/report the hash before this post-send readiness check.  If the
      // wallet changed after broadcast, run() surfaces the interruption while
      // the same hash remains available for explicit verification retry.
      await ensureWalletReady();
      return result;
    });
  }

  function randomId() {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
    throw new Error("browser randomness unavailable");
  }

  async function preview() {
    return run(async () => {
      const csvNode = $("csv");
      const csvText = csvNode ? csvNode.value : "";
      if (!csvText) throw new Error("CSV required");
      state.idempotencyKey = state.idempotencyKey || randomId();
      const result = await request("/api/preview", "POST", {csv_text: csvText, idempotency_key: state.idempotencyKey});
      if (!result || typeof result.preview_id !== "string") throw new Error("preview invalid");
      state.previewId = result.preview_id;
      setMessage(t("quote_fixed"));
      return result;
    });
  }

  function updatePurchase(result) {
    state.purchaseId = result && (result.purchase_id || result.id) || state.purchaseId;
    if (result && typeof result.preview_id === "string" && result.preview_id) state.previewId = result.preview_id;
    state.purchaseState = result && (result.state || result.status) || null;
    state.purchaseSettlement = verifiedPurchaseSettlement(result && result.settlement);
    const settlement = result && result.settlement;
    // Only an explicitly pending payment of an order awaiting reconciliation is
    // shown before verification; an inconsistent settlement is never linked.
    state.purchasePendingTxHash = !state.purchaseSettlement && settlement && typeof settlement === "object"
      && settlement.status === "pending" && settlement.verified === false
      && RECONCILE_STATES.includes(state.purchaseState)
      ? hash(settlement.transaction_hash) || null
      : null;
    const stateText = state.purchaseState || t("no_order");
    text("purchase-status", stateText);
    const purchaseInput = $("purchase-id");
    if (state.purchaseId && purchaseInput) purchaseInput.value = state.purchaseId;
    const output = result && result.service_result;
    state.purchaseServiceMode = output && typeof output === "object" && typeof output.settlement_mode === "string"
      ? output.settlement_mode
      : null;
    const resultNode = $("result");
    if (resultNode) resultNode.textContent = output ? JSON.stringify(output, null, 2) : t("query_or_recover");
    return result;
  }

  function stopReconcile() {
    if (state.reconcileTimer !== null && typeof clearTimeout === "function") clearTimeout(state.reconcileTimer);
    state.reconcileTimer = null;
  }

  function scheduleReconcile() {
    stopReconcile();
    if (typeof setTimeout !== "function") return;
    if (!state.purchaseId || !RECONCILE_STATES.includes(state.purchaseState)) {
      state.reconcileAttempts = 0;
      return;
    }
    if (state.reconcileAttempts >= RECONCILE_MAX_ATTEMPTS) {
      setMessage(t("reconcile_timeout"));
      return;
    }
    state.reconcileTimer = setTimeout(async () => {
      state.reconcileTimer = null;
      state.reconcileAttempts += 1;
      const result = await recoverPurchase();
      // Another action was running: try again later on the same order.
      if (result === null && state.reconcileTimer === null) scheduleReconcile();
    }, RECONCILE_DELAY_MS);
  }

  function purchaseProgressMessage(result) {
    const current = result && (result.state || result.status);
    if (current === "delivered") return t("delivered");
    if (RECONCILE_STATES.includes(current) && state.purchasePendingTxHash) {
      return t("payment_onchain", {hash: state.purchasePendingTxHash});
    }
    if (current === "paid_but_undelivered") return t("paid_retrying");
    return t("order_processing");
  }

  async function executePurchase() {
    return run(async () => {
      if (!state.previewId) throw new Error("preview required");
      state.paying = true;
      setMessage(t("paying_progress"));
      render();
      try {
        const result = await request("/api/execute", "POST", {preview_id: state.previewId});
        updatePurchase(result);
        setMessage(purchaseProgressMessage(result));
        state.reconcileAttempts = 0;
        scheduleReconcile();
        return result;
      } finally {
        state.paying = false;
      }
    });
  }

  async function queryPurchase() {
    return run(async () => {
      const input = $("purchase-id");
      const purchaseId = input && input.value ? input.value.trim() : state.purchaseId;
      if (!purchaseId) throw new Error("purchase required");
      const result = await request(`/api/purchases/${encodeURIComponent(purchaseId)}`);
      return updatePurchase(result);
    });
  }

  async function recoverPurchase() {
    return run(async () => {
      const input = $("purchase-id");
      const purchaseId = input && input.value ? input.value.trim() : state.purchaseId;
      if (!purchaseId) throw new Error("purchase required");
      const result = await request(`/api/purchases/${encodeURIComponent(purchaseId)}/recover`, "POST", {});
      updatePurchase(result);
      setMessage(result && result.state === "delivered"
        ? t("recovered")
        : purchaseProgressMessage(result),
      );
      scheduleReconcile();
      return result;
    });
  }

  function revokeData(grantId) {
    const normalized = bytes32(grantId, "grant id");
    return `0x${REVOKE_SELECTOR}${normalized.slice(2)}`;
  }

  function validateRevokeTransaction(payload, expected) {
    const tx = payload && payload.transaction;
    if (!tx || typeof tx !== "object") throw new Error("revoke transaction invalid");
    if (!exactKeys(tx, ["from", "to", "value", "data", "chainId", "gas", "gasPrice"])) {
      throw new Error("revoke transaction schema invalid");
    }
    const configuredGrantId = field(expected.onboarding, "chain_grant_id", "chainGrantId");
    const normalizedGrantId = bytes32(configuredGrantId, "configured chain grant id");
    const suppliedGrantId = field(payload, "grant_id", "grantId", "chain_grant_id", "chainGrantId")
      ?? field(tx, "grant_id", "grantId", "chain_grant_id", "chainGrantId");
    if (suppliedGrantId !== undefined
        && bytes32(suppliedGrantId, "revoke grant id") !== normalizedGrantId) {
      throw new Error("revoke grant id invalid");
    }
    const expectedOwner = normalizeAddress(expected.owner);
    const expectedExecutor = normalizeAddress(expected.executor);
    if (!expectedOwner || !expectedExecutor) throw new Error("revoke configuration invalid");
    if (normalizeAddress(tx.from) !== expectedOwner) throw new Error("revoke owner invalid");
    if (normalizeAddress(tx.to) !== expectedExecutor) throw new Error("revoke executor invalid");
    const network = networkFor(expected.chain_id);
    if (parseChainId(tx.chainId) !== network.id) throw new Error("revoke chain invalid");
    if (typeof tx.value !== "string" || tx.value.toLowerCase() !== "0x0") throw new Error("revoke value invalid");
    const data = revokeData(normalizedGrantId);
    if (typeof tx.data !== "string" || tx.data.toLowerCase() !== data) throw new Error("revoke data invalid");
    return {from: expectedOwner, to: expectedExecutor, value: "0x0", data, chainId: network.hex,
      gas: boundedQuantity(tx.gas, "gas", MAX_TX_GAS),
      gasPrice: boundedQuantity(tx.gasPrice, "gasPrice", MAX_GAS_PRICE_WEI)};
  }

  async function prepareRevoke() {
    return run(async () => {
      const result = await request("/api/revoke/prepare", "POST", {});
      const expected = statusData();
      state.coreRevoked = !!(result && (
        result.core_revoked === true ||
        result.core_status === "revoked" ||
        result.core && result.core.status === "revoked" ||
        expected.onboarding && (expected.onboarding.phase === "revoked" || expected.onboarding.grant_status === "revoked")
      )) || state.coreRevoked;
      if (result && result.transaction) state.revokeTransaction = validateRevokeTransaction(result, expected);
      const resultHash = hash(result && result.transaction_hash);
      if (resultHash) state.revokeTxHash = resultHash;
      state.revokePrepared = !!state.revokeTransaction || !!state.revokeTxHash;
      if (state.revokeTxHash) {
        const input = $("revoke-hash");
        if (input) input.value = state.revokeTxHash;
        addTxLink("tx-links", state.revokeTxHash);
      }
      text("core-revoked", state.coreRevoked ? t("core_revoked") : t("core_pending"));
      setMessage(state.revokeTxHash
        ? t("revoke_core_hash")
        : state.revokePrepared
          ? t("revoke_core_prepared")
          : t("revoke_core_done"),
      );
      return result;
    });
  }

  async function verifyRevokeAction(hashValue = state.revokeTxHash) {
      const txHash = hash(hashValue || $("revoke-hash") && $("revoke-hash").value);
      if (!txHash) throw new Error("revoke hash invalid");
      state.revokeTxHash = txHash;
      state.chainRevoked = false;
      let result;
      try {
        result = await request("/api/revoke/verify", "POST", {transaction_hash: txHash});
      } catch (error) {
        if (!error || error.status !== 409) throw error;
        try {
          await refreshStatus();
        } catch (_) {
          state.revokeTxHash = txHash;
          setMessage(t("revoke_unavailable"));
          render();
          return null;
        }
        if (state.revokeTxHash) {
          setMessage(t("revoke_retry"));
        } else {
          setMessage(t("revoke_rejected"));
        }
        render();
        return null;
      }
      state.chainRevoked = !!(result && (result.verified === true || result.status === "verified"));
      const rejected = !!(result && result.status === "rejected");
      if (rejected) {
        state.revokeRejectedTxHash = hash(result.rejected_transaction_hash) || txHash;
        state.revokeTxHash = null;
        state.revokePrepared = false;
        state.revokeTransaction = null;
        const input = $("revoke-hash");
        if (input) input.value = "";
      }
      addTxLink("tx-links", txHash);
      text("chain-revoked", state.chainRevoked ? t("chain_revoked") : t("chain_pending"));
      setMessage(state.chainRevoked
        ? t("revoke_both")
        : rejected
          ? t("revoke_rejected")
          : t("revoke_pending_chain"),
      );
      return result;
  }

  async function verifyRevoke(hashValue = state.revokeTxHash) {
    return run(() => verifyRevokeAction(hashValue));
  }

  async function sendRevoke() {
    return run(async () => {
      if (!state.revokeTransaction) throw new Error("revoke preparation required");
      await ensureWalletReady();
      const txHash = hash(await providerRequest("eth_sendTransaction", [state.revokeTransaction]));
      if (!txHash) throw new Error("revoke hash invalid");
      state.revokeTxHash = txHash;
      state.revokePrepared = true;
      const hashInput = $("revoke-hash");
      if (hashInput) hashInput.value = txHash;
      addTxLink("tx-links", txHash);
      render();
      const result = await verifyRevokeAction(txHash);
      // As with allowance, preserve and submit the returned hash before any
      // post-send wallet readiness check can observe an account/chain change.
      await ensureWalletReady();
      return result;
    });
  }

  function addTxLink(id, value) {
    const txHash = hash(value);
    const node = $(id);
    if (!node || !txHash || !state.status) return;
    const link = document.createElement("a");
    link.href = `${activeNetwork().explorerTx}${txHash}`;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = txHash;
    node.replaceChildren(link);
  }

  function render() {
    const current = state.status;
    if (current) {
      text("owner", current.owner);
      text("chain", current.chain_id);
      text("network-label", `${networkLabel()} · ${current.chain_id}`);
      text("mode", current.mode);
      text("token", current.token);
      text("executor", current.executor);
      text("payee", current.payee);
      text("balance", field(current, "balance", "token_balance", "token_balance_display"));
      text("phase", state.phase);
      const terms = current.terms || {};
      text("service-price", t("service_price", {price: priceLabel()}));
      text("execute", state.paying ? t("paying") : t("buy_price", {price: priceLabel()}));
      text("terms", t("terms", {total: field(terms, "total") || "—", per_payment: field(terms, "per_payment") || "—",
        price: field(terms, "price") || "—"}));
      const commerce = current.commerce;
      const commerceNode = $("commerce");
      if (commerceNode) {
        const settlementSummary = purchaseSettlementSummary();
        const commerceText = commerce ? JSON.stringify(commerce, null, 2) : t("no_snapshot");
        commerceNode.textContent = settlementSummary ? `${settlementSummary}\n\n${commerceText}` : commerceText;
      }
    }
    text("wallet-address", state.account || t("not_connected"));
    text("wallet-chain", state.chainId || t("not_connected"));
    text("allowance-status", state.allowanceVerified ? t("allowance_verified")
      : state.allowanceVerificationPending ? t("allowance_pending") : t("allowance_none"));
    text("core-revoked", state.coreRevoked ? t("core_revoked") : t("core_not_revoked"));
    text("chain-revoked", state.chainRevoked ? t("chain_revoked") : t("chain_pending"));
    const connectNode = $("connect");
    if (connectNode) connectNode.disabled = state.connected;
    const switchNode = $("switch-network");
    if (switchNode) switchNode.disabled = !state.provider && !provider();
    const phase = state.phase;
    const action = (id, disabled) => { const node = $(id); if (node) node.disabled = !!disabled; };
    const allowanceHash = $("allowance-hash");
    action("wallet-verify", !state.connected || phase !== "wallet");
    action("grant-verify", !state.connected || phase !== "core_grant");
    action("budget-bind", !state.connected || phase !== "budget_grant");
    action("allowance-approve", !state.connected || phase !== "allowance" || !!state.allowanceTxHash);
    const enteredAllowanceHash = allowanceHash && hash(allowanceHash.value);
    // Keep verification explicitly retryable for a known hash, including
    // after a wallet event or a reload; this never initiates another send.
    action("allowance-verify", !(state.allowanceTxHash || enteredAllowanceHash));
    action("preview", !state.connected || phase !== "ready" || !!state.previewId);
    action("execute", state.paying || !state.previewId
      || !!state.purchaseState && ["delivered", ...RECONCILE_STATES].includes(state.purchaseState));
    const purchaseInput = $("purchase-id");
    const purchaseId = purchaseInput && purchaseInput.value ? purchaseInput.value.trim() : state.purchaseId;
    action("purchase-query", !purchaseId);
    action("purchase-recover", !purchaseId);
    const revokeHash = $("revoke-hash");
    const enteredRevokeHash = revokeHash && hash(revokeHash.value);
    const canPrepareRevoke = phase === "ready" || state.coreRevoked;
    action("revoke-prepare", !state.connected || !canPrepareRevoke || state.revokePrepared);
    action("revoke-chain", !state.connected || !state.revokePrepared || !!state.revokeTxHash);
    action("revoke-verify", !(state.revokeTxHash || enteredRevokeHash) || state.chainRevoked);
    if (allowanceHash && state.allowanceTxHash && !allowanceHash.value) allowanceHash.value = state.allowanceTxHash;
    if (revokeHash && state.revokeTxHash && !revokeHash.value) revokeHash.value = state.revokeTxHash;
    if (state.purchaseSettlement) {
      addTxLink("tx-links", state.purchaseSettlement.transaction_hash);
    } else if (state.purchasePendingTxHash) {
      addTxLink("tx-links", state.purchasePendingTxHash);
    } else {
      if (state.allowanceTxHash) addTxLink("tx-links", state.allowanceTxHash);
      if (state.revokeTxHash) addTxLink("tx-links", state.revokeTxHash);
    }
  }

  function bindDom() {
    const handlers = {
      connect,
      "switch-network": switchNetwork,
      "wallet-verify": verifyWallet,
      "grant-verify": verifyGrant,
      "budget-bind": bindBudget,
      "allowance-approve": approveAllowance,
      "allowance-verify": () => verifyAllowance(),
      preview,
      execute: executePurchase,
      "purchase-query": queryPurchase,
      "purchase-recover": recoverPurchase,
      "revoke-prepare": prepareRevoke,
      "revoke-chain": sendRevoke,
      "revoke-verify": () => verifyRevoke(),
    };
    for (const [id, handler] of Object.entries(handlers)) {
      const node = $(id);
      if (node) node.onclick = () => handler();
    }
    const allowanceHash = $("allowance-hash");
    if (allowanceHash) allowanceHash.oninput = () => render();
    const revokeHash = $("revoke-hash");
    if (revokeHash) revokeHash.oninput = () => render();
    const purchaseInput = $("purchase-id");
    if (purchaseInput) purchaseInput.oninput = () => render();
  }

  async function init() {
    if (!state.initPromise) {
      state.initPromise = (async () => {
        applyStaticText();
        bindProvider(provider());
        bindDom();
        await ensureSession();
        await refreshStatus();
        setMessage(t("ready_prompt"));
        render();
      })().catch((error) => {
        setMessage(friendlyError(error));
        render();
        return null;
      });
    }
    return state.initPromise;
  }

  const publicApi = {
    init,
    connect,
    switchNetwork,
    verifyWallet,
    verifyGrant,
    bindBudget,
    approveAllowance,
    verifyAllowance,
    preview,
    execute: executePurchase,
    queryPurchase,
    recoverPurchase,
    prepareRevoke,
    sendRevoke,
    verifyRevoke,
    validateTypedData,
    validateAllowanceTransaction,
    validateRevokeTransaction,
    languages: () => Object.fromEntries(Object.entries(MESSAGES).map(
      ([name, table]) => [name, Object.keys(table).sort()])),
    state: () => ({
      phase: state.phase,
      connected: state.connected,
      account: state.account,
      chain_id: state.chainId,
      allowance_tx_hash: state.allowanceTxHash,
      allowance_verification_pending: state.allowanceVerificationPending,
      allowance_verified: state.allowanceVerified,
      allowance_rejected_tx_hash: state.allowanceRejectedTxHash,
      preview_id: state.previewId,
      purchase_id: state.purchaseId,
      purchase_state: state.purchaseState,
      core_revoked: state.coreRevoked,
      revoke_prepared: state.revokePrepared,
      revoke_tx_hash: state.revokeTxHash,
      revoke_rejected_tx_hash: state.revokeRejectedTxHash,
      chain_revoked: state.chainRevoked,
      message: state.message,
    }),
  };

  globalThis.PublicWalletUI = publicApi;
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => { void init(); });
    else void init();
  }
})();
