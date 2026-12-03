# ME 测试网演示运行手册（外部钱包 + KMS）

适用范围：在 ME 测试网（Hub EVM，chain ID 400）上跑一次真实的买方授权和购买。流程和 Monad 版一样（见 [../monad/kms-quickstart.md](../monad/kms-quickstart.md)），本文只写 ME 不同的地方。**不涉及真实资产**：TestUSD 没有任何价值，gas 用测试 MEC。

## 和 Monad 的区别

| 项目 | Monad | ME |
|---|---|---|
| `mode` / chain | `monad_testnet` / 10143 | `me_testnet` / 400 |
| `rpc_urls` | 两个独立的 EVM RPC | 第 1 个是 EVM RPC（HTTP），第 2 个是**独立的 HTTPS CometBFT 节点** |
| 结算确认 | 两个 EVM RPC 一致 | EVM 收据 + CometBFT 节点上的交易结果、区块哈希、正式 commit 全部一致 |
| 合约 | `contracts/out` | `contracts/out-me`（`FOUNDRY_PROFILE=me`，paris） |
| 原生币 | MON | MEC |
| 浏览器 | testnet.monadexplorer.com | www.explorer-testnet.me |

代码层面：签名进程、Core 和 canary 只在 public 组合里**显式**接受 ME。hosted 产品和 ERC-8004 脚本仍然只支持 Monad。

## 第 0 步：准备地址和测试币

- **relayer**（KMS gas 密钥地址）：需要少量 MEC 付 gas。ME 的 gas 价格约 15 wei，转 0.1 MEC 就足够跑很多次。
- **payee**（收款地址）：必须是一个 ME ID 的主地址或子账户，ME ID 状态为 `DID_STATUS_ACTIVE`，KYC 至少 2 级，否则所有新购买都会被拒（见“卖方 ME ID 守卫”）。payee 写在链上授权里，**换 payee 必须重新授权**。
- **买方**（OKX 钱包地址，即 `owner`）：需要
  - 少量 MEC，用来发 approve 和 revoke 交易；
  - 至少 1 TestUSD（`1000000` 个最小单位）。从部署钱包转出，部署钱包持有全部 100 万 TestUSD。
- 从部署钱包转账时，用 `cast send ... --account me-testnet-deployer`，私钥留在本机 keystore 里。

## 第 1 步：私有配置

在仓库外准备 `configuration.json`，格式和 Monad 一样（`deployment` + `signer_configuration`）：

- `deployment`：从 [examples/monad_commerce/me.example.json](../../examples/monad_commerce/me.example.json) 复制，填入 `payee`、`owner`、`execution_signer`、`relayer`、`domain`。合约地址和 code hash 已经预填，2026-11-30 已对链上实际代码核对过。
- `signer_configuration.scope.network`：必须和 `deployment` 的网络字段**完全一致**，包括两个 RPC 的顺序。
- `nonce_min` / `nonce_max`：按 relayer 在 **ME 上**的当前 nonce 填，不能沿用 Monad 的数值。区间最多跨 8 个 nonce。
- 多服务（可选）：在 `signer_configuration.scope` 里加 `"extra_service_amounts_atomic": [2000, 3000, 5000]`，现金流汇总、异常审计、分类洞察 3 个服务就可以购买。
  - 这 3 个金额必须和目录里的价格**完全一致**，否则 Core 启动失败。
  - 加了这一项后，KMS 签名器只签这 3 个金额加上 `service_amount_atomic`；Core 的资源白名单同时加入这 3 个服务地址。
  - "现金流预测"服务永远不在白名单里，用来演示 Core 拒付。
  - 签名过的授权里不包含服务地址，所以改这一项**不需要**重新授权，重启操作页面即可。
  - 不加这一项时，行为和以前完全一样：只有 CSV 对账可以购买。

- 卖方 ME ID 守卫（`me_testnet` 下**始终开启**，不能关闭）：可选的顶层 `metaearth_identity` 只能调整参数，不能关闭守卫：
  - `min_kyc_level`：默认 `KYC_LEVEL_TWO`，最低只能设为 `KYC_LEVEL_ONE`；
  - `expected_me_id`：填了以后，payee 必须属于这个 ME ID；
  - `rest_url`：默认 `https://beta-hub-1317.explorer-testnet.me`，必须是 https 根地址。

## 卖方 ME ID 守卫

- 每次报价、首次执行、恢复未付款的订单之前，都会**重新**查询 payee 的 ME ID：先按主地址查，查不到再按子账户查；再按 ME ID 重读一次，两次结果必须一致；最后检查状态和 KYC 等级。
- 核验不通过时，返回 `state: identity_refused`、`reason_code: SERVICE_IDENTITY_UNVERIFIED`，`service_identity.reason_code` 给出具体原因：`ME_ID_NOT_BOUND`、`ME_ID_KYC_INSUFFICIENT`、`ME_ID_INACTIVE`、`ME_ID_MISMATCH`、`ME_ID_PAYEE_MISMATCH`、`ME_ID_UNAVAILABLE` 等。这类请求不会进入市场，也不会付款。
- 查询失败（超时、REST 出错）一律按拒绝处理，不会放行。
- **已经开始付款的订单不受影响**：状态是 `payment_submitted`、`paid_but_undelivered`、`delivered`，或者已有结算交易哈希时，执行和恢复都不再查身份，保证已付款的订单一定能交付。
- 状态接口、服务搜索和服务详情都带有 `service_identity` 字段，操作页面显示为“卖方 ME ID”。展示用的结果最多缓存 60 秒；付款前的检查从不使用缓存。

## 第 2 步：只读预检

```bash
PYTHONPATH=. python3 -m scripts.monad.preflight /absolute/private/deployment.json --rpc-check
```

结果必须是 `"status": "deployed_configuration_verified"`，`finality_rule` 为 `cometbft_commit`，`observations` 里 `evm` 和 `cometbft` 的区块哈希相同。

## 第 3 步：运行操作页面

和 Monad 相同：

```bash
python -m examples.monad_commerce.public_api --config /absolute/private/configuration.json --state-dir /absolute/private/state --port 8091
```

页面右上角会显示 `ME Testnet · 400`。点“切换／添加测试网”时，钱包会被要求添加链 400。

**已知风险**：ME 唯一公开的 EVM RPC 是 `http://118.175.0.249:8545`（HTTP）。部分钱包添加网络时会拒绝 HTTP 的 RPC 地址，这一步要先实测。

## 第 4 步：记录证据

把 approve 交易、购买结算交易（带 `two_rpc_verified: true` 和 `finality_kind: me_cometbft`）和交付结果记录到 [acceptance.md](acceptance.md)。不要公开签名过的授权、原始签名交易和私有状态目录。
