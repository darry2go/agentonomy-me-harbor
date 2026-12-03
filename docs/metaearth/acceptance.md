# ME 测试网验收记录

## 2026-11-26 合约部署

ME 测试网（Hub EVM，chain ID 400，Cosmos 链 `mechain_400-1`）。部署方式和检查规则见 [deployment.md](deployment.md)。**不涉及真实资产**：TestUSD 没有任何价值，gas 用的是水龙头领来的测试 MEC。

| 项目 | 值 |
|---|---|
| 部署钱包 / TestUSD owner | `0xaea0b8fe6db86df1efc16cf249340c1c37732ab9`（`me146st3lndhpklrm7pdneyjdqvrsmhx24egwmavj`） |
| AgentonomyTestUSD | `0x5e09f6c1a0685ad3d12cb63da0820b56f8e72ac5` |
| AgentonomyBudgetExecutor | `0x472876fb8ea26f58745302426fbb9b6aeb9b5afc` |
| TestUSD 部署交易 | `0x2ffe09ce4961fac901f5ab7f09c7e7dc9f23fbf709903276fabf28dc3baed24c`，区块 5526407，区块哈希 `0xc1abeb7a40314a8edad2b7584eebb36fae25ac8b9881c6438d1fd7c93ec4d3c1` |
| 执行器部署交易 | `0xbc829bff476dd82bb944f3645f12d9f89f749bc184ce30f90f3d3b23fc21dcb6`，区块 5526410，区块哈希 `0x8437b4e858b6e79a148dc7f394f1c12d653507ee047884c8ce5d6c75d747f722` |
| 供应量 | 1,000,000 TestUSD（`1000000000000` 个最小单位，6 位小数），全部在 owner 手里 |
| 编译配置 | `FOUNDRY_PROFILE=me`（`evm_version = "paris"`），与 2026-11-26 的模拟预测地址一致（nonce 0、1） |

浏览器：<https://explorer.mec.me>

### 核验状态：独立交叉核验通过（2026-11-30）

**正式核验（独立 HTTPS CometBFT 节点）：`verified`。** 2026-11-30 06:02 UTC，独立节点 `https://beta-hub-26657.explorer-testnet.me` 恢复同步（高度 5592681）。用 [deployment.md](deployment.md) 第 6 步的原命令重跑，结果是 `"status": "verified"`，退出码 0，两个区块哈希与下面的诊断结果完全一致。

#### 2026-11-26 的记录：独立节点停摆期间

当时正式核验的结果一直是 `"status": "pending"`。这不是部署有问题：

- 独立节点 `https://beta-hub-26657.explorer-testnet.me`（以及同域名的 REST `beta-hub-1317`）从 **2026-11-26 07:09:56 UTC 起停在区块 5523300**，`catching_up` 为 false，之后不再前进；
- 两笔部署交易在区块 5526407 和 5526410，比它停住的位置更新，所以这个节点查不到，脚本按设计判为 pending，不会当成已确认。

**诊断核验（同主机 CometBFT 节点，不算独立）：`verified`。** 用同一套检查逻辑，把 CometBFT 来源换成 `http://118.175.0.249:26657`（和 EVM RPC 在同一台机器上，所以只能当诊断参考），全部检查通过：

```json
{
  "status": "verified",
  "chain_id": 400,
  "token": {"address": "0x5e09f6c1a0685ad3d12cb63da0820b56f8e72ac5", "symbol": "TestUSD", "decimals": 6,
            "total_supply_atomic": "1000000000000", "owner_balance_atomic": "1000000000000"},
  "executor": {"address": "0x472876fb8ea26f58745302426fbb9b6aeb9b5afc",
               "token": "0x5e09f6c1a0685ad3d12cb63da0820b56f8e72ac5",
               "execution_chain_id": 400, "domain_separator_matches": true},
  "deployment_transactions": [
    {"transaction_hash": "0x2ffe09ce4961fac901f5ab7f09c7e7dc9f23fbf709903276fabf28dc3baed24c",
     "block_number": 5526407, "block_hash": "0xc1abeb7a40314a8edad2b7584eebb36fae25ac8b9881c6438d1fd7c93ec4d3c1"},
    {"transaction_hash": "0xbc829bff476dd82bb944f3645f12d9f89f749bc184ce30f90f3d3b23fc21dcb6",
     "block_number": 5526410, "block_hash": "0x8437b4e858b6e79a148dc7f394f1c12d653507ee047884c8ce5d6c75d747f722"}
  ],
  "real_funds": false
}
```

覆盖的检查：两笔交易的 EVM 收据和 CometBFT 执行结果都是成功，区块哈希一致，区块已有正式 commit；收据里创建的合约地址正确；链上代码没有 ME 不支持的指令；TestUSD 的符号、小数位、总供应量和 owner 余额都正确；执行器绑定了这个 TestUSD 和链 400，`DOMAIN_SEPARATOR` 与执行器自身地址算出来的一致。

### 待办与风险

- ~~独立节点恢复后重跑正式核验~~：2026-11-30 已完成，见上文。
- **对演示的影响**（独立节点 11-26 从 07:09 到至少 11:58 UTC 都没恢复，演示前要再确认它在正常同步）：运行时的结算确认（`me_observations`）同样要求独立 HTTPS CometBFT 节点。节点停住期间，所有 ME 结算都会停在 pending，也就是按设计安全失败，不会误判成成功。但这样演示就跑不完整。需要尽快确认这个节点是临时故障，还是要换一个独立数据源（比如向 ME 团队要另一个公开的 HTTPS RPC）。不能为了让演示跑通而改用同主机节点。

## 2026-12-01 首次端到端购买（外部钱包 + KMS）

ME 测试网上第一次完整跑通：买方用 OKX 钱包授权预算，购买由 KMS 执行签名和 KMS relayer 完成，结算经 EVM 收据和独立 CometBFT 节点双源确认后交付。**不涉及真实资产**：TestUSD 没有任何价值，gas 用测试 MEC。流程见 [demo-runbook.md](demo-runbook.md)。

本记录不包含签过名的授权、原始签名交易、AWS 配置、会话凭证、私有状态目录、CSV 输入或报告正文。

### 运行环境

| 项目 | 值 |
|---|---|
| 代码 | 分支 `metaearth-hackathon`，提交 `cc9893b` |
| 运行方式 | 本机操作页面 `examples.monad_commerce.public_api`，只监听 `127.0.0.1` |
| 网络 | `me_testnet` / chain 400；EVM RPC `http://118.175.0.249:8545`，独立 CometBFT 节点 `https://beta-hub-26657.explorer-testnet.me` |
| 启动预检 | `deployed_configuration_verified`，`finality_rule: cometbft_commit`；合约代码哈希与部署记录一致 |
| 买方（owner，OKX 钱包） | `0xcc5a7032ab92bedf669f1b79ae0f7df45014143f` |
| 执行签名（KMS） | `0x968dbabb8dca19c4a8174a260cc40db66bdb7915` |
| relayer / payee（KMS） | `0xbdcb39ac5ff83485cb35160f0ddaa0b7446ee009` |
| 预算条款 | 总额 1.00、单笔上限 0.50 TestUSD；服务价格 `1000` 个最小单位 = **0.001 TestUSD** |

KMS 通过临时角色会话使用（12 小时，带只允许这两把密钥的会话策略）。启动时签名进程依次核对会话身份、密钥元数据、公钥推出的地址和签名 DryRun，全部通过后才接受请求。

### 钱包授权（买方签名）

| 步骤 | 结果 |
|---|---|
| 1 · 验证钱包身份 | 通过（消息签名，无链上交易） |
| 2 · 签署业务预算（Core 授权） | 通过（消息签名，无链上交易） |
| 3 · 绑定链上预算（EIP-712 SpendGrant） | 通过（结构化签名，无链上交易） |
| 4 · 授权 1.00 TestUSD | approve 交易 [`0xe75681cdc00494d3eee4695457843a35b80ee1197e12530ba9c9b107231d580c`](https://explorer.mec.me/tx/0xe75681cdc00494d3eee4695457843a35b80ee1197e12530ba9c9b107231d580c)，status 1，区块 5612014，区块哈希 `0x6db64af2736b157cb70bea6bb92f176c9bfba8265b9fed8b53fb3b55711d60e1`；页面复验通过 |

### 购买与交付

点“确认购买”后钱包不再弹窗：付款由 KMS 执行签名和 relayer 在买方已签的预算内完成，链上执行器再独立核对预算签名、执行签名、金额上限和 payee。

| 项目 | 值 |
|---|---|
| 报价 / 订单 | `preview_9cb14175f535` / `purchase_9cb14175f535` |
| 付款交易 | [`0x78441df125449ed5ec4b01db395399220569c020919d1b40a319acf0889cacaa`](https://explorer.mec.me/tx/0x78441df125449ed5ec4b01db395399220569c020919d1b40a319acf0889cacaa) |
| 收据 | status 1，relayer → 执行器，区块 5612048，区块哈希 `0x6cc4bcaf8f9fae81e99d02cbc6e880d43e4065b08ae7c14ed8a56985068ad29c` |
| 结算确认 | `verified: true`，`two_rpc_verified: true`，`finality_kind: me_cometbft`；确认边界区块 5612157，哈希 `0x5236a52c5610a1baa53ef33a77275821c6532d610abc801afb3347fdf2d3dc0d` |
| 金额 | `1000` 个最小单位 = 0.001 TestUSD |
| 状态变化 | `payment_submitted`（`PAYMENT_RECONCILIATION_PENDING`）→ 用同一订单恢复 → `delivered` |
| 回执 | `fund_receipt_reserve_ff4dcdaee27e` |
| 输入哈希 | `0x46e0069db6a41daba585669df58722050c7c93843112e58c51c89179b95afc17` |
| 输出哈希 | `0x0595289abe717d1762dd9aef71fd0e56c8e3594bdfa0cb159495c014c898d41a` |
| 时间（UTC） | 下单 2026-12-01 08:28:16，交付 08:38:03 |

付款上链时，所在区块还没进入 EVM 和 CometBFT 共同确认的边界，所以订单按设计停在 `payment_submitted`，不会把未确认的付款当成功。边界越过该区块后，用“恢复同一订单交付”对**原来那笔**交易重新对账，结算通过后交付。

### 没有重复扣款

| 项目 | 购买前 | 交付后 |
|---|---|---|
| relayer nonce | 0 | 1（整个过程只有一笔付款交易） |
| 买方 TestUSD | 5.000000 | 4.999000 |
| 买方对执行器的 allowance | 1.000000 | 0.999000 |
| payee TestUSD | 0 | 0.001000 |

恢复操作只对原交易重新对账并交付，没有创建新的付款。

### 本次发现的问题

1. **页面价格文字写死**：CSV 区域标题和“确认购买”按钮显示 `0.30 TestUSD`，实际价格是 0.001（右侧预算条款显示正确）。不影响扣款金额，录制前要修。
2. **购买没有进度反馈**：点击后只改了底部状态文字，看起来像没反应。需要显示支付中、交易哈希、等待确认和完成状态。
3. **付款确认后不会自动对账**：要手动点“恢复同一订单交付”才会交付。应在确认边界越过后自动对账（仍然只针对原交易）。
4. **Foundry `cast send` 读不了 ME 的收据**：ME 的交易收据里没有 `effectiveGasPrice` 字段，`cast send` 报 `missing field effectiveGasPrice`，但交易其实已经上链。操作员第一次转账时因此重试了一次，relayer 多收了 0.1 测试 MEC（无害）。转账要加 `--async`，再单独核对结果，报错后不要直接重发。
5. **浏览器地址**：`https://www.explorer-testnet.me` 本次访问无响应，`https://explorer.mec.me` 能查到这两笔交易。钱包添加网络时用的浏览器地址需要复核。
6. OKX 钱包里链 400 的原生币显示为 **HPN**（钱包里已有的网络配置），和 MEC 是同一个原生币，不影响使用。

独立 CometBFT 节点本次一直正常同步，11-26 记录的停摆风险没有复现，但演示前仍要先确认它在同步。

## 2026-12-03 MCP 智能体购买多个服务

AI 智能体通过 MCP（`examples.monad_commerce.public_node`，stdio）在买方已签的预算内购买两个不同价格的服务，并尝试购买一个 Core 策略不允许的服务。整个过程钱包没有弹窗。**不涉及真实资产**：TestUSD 没有任何价值，gas 用测试 MEC。

本记录不包含签过名的授权、原始签名交易、AWS 配置、会话凭证、私有状态目录、CSV 输入或报告正文。

### 运行环境

| 项目 | 值 |
|---|---|
| 代码 | 分支 `metaearth-hackathon`，提交 `6095e74`（运行时已加载该提交内容） |
| 多服务开关 | 私有签名范围 `extra_service_amounts_atomic: [2000, 3000, 5000]`；Core 资源白名单由它推导，两者不一致时启动失败。签名的授权不包含服务地址，所以开启后不需要重新授权 |
| 网络 | 同 12-01：`me_testnet` / chain 400，独立 CometBFT 节点 `https://beta-hub-26657.explorer-testnet.me` |
| 地址 | 买方、KMS 执行签名、relayer / payee 均与 12-01 相同 |
| 目录 | CSV 对账 0.001、月度现金流汇总 0.002、异常审计 0.003、分类洞察 0.005（可付款）；现金流预测 0.008（永远不在 Core 白名单里） |

### 授权过期时被拒绝（02:29 UTC）

12-01 签的授权有效期 24 小时，已经过期。此时 MCP 下单 CSV 对账，Core 返回 `confirmation_required` / `SPENDING_GRANT_REQUIRED`，没有签名也没有广播：relayer nonce 保持 1，买方余额保持 4.999000。之后把旧状态目录改名保留，买方重新授权。

### 重新授权（买方签名）

| 步骤 | 结果 |
|---|---|
| 1–3 · 钱包身份、Core 授权、链上预算绑定 | 通过（两次消息签名、一次 EIP-712 签名，无链上交易）；链上预算 `grant_hash` `0xa19e112d7c295f92d498761c5dbb10927281547ac0ae91109152dc6ba075fa98` |
| 4 · 授权 1.00 TestUSD | approve 交易 [`0xe9ff5269e1205c08f742abc5a6a3ec2fd6b645bc1ef23f9ad2c7cbf2e370bd6d`](https://explorer.mec.me/tx/0xe9ff5269e1205c08f742abc5a6a3ec2fd6b645bc1ef23f9ad2c7cbf2e370bd6d)，status 1，区块 5642865，区块哈希 `0x142d40f7fe2ff4e9ba45368ac235e9c8dfb0dfaf2079ab61f5f7f77cf89ab952`；CometBFT 节点间歇无响应，Core 复验重试几次后通过 |

### MCP 购买与交付

三笔订单都由 MCP 发起，操作页面活动列表标为“智能体 · MCP”。

| 项目 | CSV 对账 | 月度现金流汇总 | 现金流预测 |
|---|---|---|---|
| 报价 / 订单 | `preview_0ffcf98dd6b5` / `purchase_0ffcf98dd6b5` | `preview_0206856b5f40` / `purchase_0206856b5f40` | `preview_25fba8abfd35` / `purchase_25fba8abfd35` |
| 结果 | `delivered` | `payment_submitted`（`PAYMENT_RECONCILIATION_PENDING`）→ 同一报价重试 → `delivered` | `confirmation_required` / `RISK_PROVIDER_DENIED`，未付款 |
| 付款交易 | [`0xb6f8ad58e195c1be232e92ffa4736eb85b6e0153810531f5f585097b64c673d5`](https://explorer.mec.me/tx/0xb6f8ad58e195c1be232e92ffa4736eb85b6e0153810531f5f585097b64c673d5) | [`0x09fd59eed11a3c0bb4d0e2ff119afd0202ff75a5870cb994740b76ce03c8d82d`](https://explorer.mec.me/tx/0x09fd59eed11a3c0bb4d0e2ff119afd0202ff75a5870cb994740b76ce03c8d82d) | 无 |
| 区块 / 区块哈希 | 5642932 / `0x50bbd8f8796000f00063031b4c6e0d0e8a6b9effb20d8f525721c5a3d6462386` | 5642940 / `0x9ead3b527292571011952820839fdefc00bd3da8504d84b77b70458c7321c176` | — |
| 确认边界 | 5642932 / 同上 | 5642944 / `0xc9111d255b10642d29b3566db67bc543ef79a04fa736190689c7e7d74364f425` | — |
| 结算确认 | `verified: true`，`two_rpc_verified: true`，`finality_kind: me_cometbft` | 同左 | — |
| 金额 | `1000` = 0.001 TestUSD | `2000` = 0.002 TestUSD | 报价 `8000`，未付 |
| 回执 | `fund_receipt_reserve_514d821f4194` | `fund_receipt_reserve_60ed990f6200` | — |
| 输入哈希 | `0x628eadb62668896ed4ca48f86b076fe42bec1f71136deffa72be674d93992aee` | 同左 | 同左 |
| 输出哈希 | `0x06fa9e7e0c6c994e0ce187e1038fc73e399d3973ba5b454cf75ecbdfc3f12a4a` | `0x3208ec28d577ddfe58a94387c642d23c84a8d923022578d85bfe5b3cc4b08e18` | — |
| 时间（UTC） | 下单 02:37:45，交付 02:38:43 | 下单 02:38:43，交付 02:39:49 | 02:39:50 |

每个服务由自己的商户实例交付，商户核对的是 Core 为该服务地址签发的回执和该服务自己的报价金额。

### 没有重复扣款

| 项目 | 购买前 | 交付后 |
|---|---|---|
| relayer nonce | 1 | 3（两笔付款各一笔交易；被拒订单没有广播） |
| 买方 TestUSD | 4.999000 | 4.996000 |
| 买方对执行器的 allowance | 1.000000（新 approve） | 0.997000 |
| payee TestUSD | 0.001000 | 0.004000 |

现金流汇总第一次执行时付款已上链但还没进入确认边界，按设计停在 `payment_submitted`；智能体按工具说明用同一报价重试，对原交易对账后交付，交易哈希不变。

### 本次发现的问题

1. **授权过期后目录仍显示“可支付”**：已修复（`6095e74`），标签现在要求授权处于 `ready`，授权状态变化时页面自动刷新目录。
2. **活动列表按 CSV 价格复验所有订单**：0.002 的订单显示为未复验，“已复验支出”少算。已修复（`2e6fb1a`），每笔订单按它所买服务的价格复验和累计。
3. **公共 MCP 工具描述过时**：写着只有 CSV 服务、报价 0.30 TestUSD。已修复（`9d09f3b`）。
4. **CometBFT 节点间歇无响应**：TLS 握手被重置，操作页面启动预检因此失败一次（按设计拒绝启动），approve 复验也重试了几次。没有改用同主机节点。录制前要先确认节点可用。
5. **授权有效期 24 小时、KMS 会话 12 小时**：重新授权、测试和录制要放在同一个时间窗内。

## 2026-12-03 收款地址换成已通过 ME ID 核验的钱包

### 为什么换

ME ID 核验模块（`86073b2`）只读查询测试网后发现：原收款地址 `0xBdCb39Ac5Ff83485cb35160F0DdAA0b7446Ee009` 没有绑定任何 ME ID（`ME_ID_NOT_BOUND`），它同时还是 gas relayer。改用已有 ME ID 的测试钱包作为收款地址，relayer 保持不变。

| 项目 | 值 |
|---|---|
| 新收款地址 | `0xaea0b8fe6db86df1efc16cf249340c1c37732ab9` = `me146st3lndhpklrm7pdneyjdqvrsmhx24egwmavj` |
| ME ID 核验 | `verified: true`，ME ID `2611260361166`，主地址绑定，`DID_STATUS_ACTIVE`，`KYC_LEVEL_TWO`，地区 `me_earth` |
| relayer | `0xBdCb39Ac5Ff83485cb35160F0DdAA0b7446Ee009`（不变，和收款地址分开） |

这个钱包在 11-26 可行性验证时是 `KYC_LEVEL_ONE`，现在是 `KYC_LEVEL_TWO`，与“进阶认证 = 2 级”的推测一致。它也持有绝大部分自部署的 TestUSD（测试代币，不是官方稳定币）。

### 重新授权

收款地址写在链上 `SpendGrant` 里，所以换地址必须由 owner 重新签名。私有配置和 KMS 签名范围里的收款地址同时修改，旧运行状态整体移走保留；只读预检 `deployed_configuration_verified`，EVM 和 CometBFT 在高度 5643197 的区块哈希一致。

| 项目 | 值 |
|---|---|
| Core 授权 | `active`，2026-12-03 03:04:12 至 2026-12-04 03:05:12 UTC |
| 链上 grant ID | `0x0768897a3f26a891e1fbf5b652a1e4a86fc316af1f26c697e3b6aac90fa74d5a` |
| grant 哈希 | `0x128f6e2a019161cf9fdb320ab9a4f205bd25a0b3d77a046816175549cf3ead00` |
| allowance 交易 | [`0x0b591d65…c249`](https://explorer.mec.me/tx/0x0b591d65fcd10674107a19370beca1110a243b4a03a5c7641401aace0552c249) |

### MCP 购买一次，钱到新地址

| 项目 | 值 |
|---|---|
| 服务 | `csv-reconciliation-v1`，0.001 TestUSD，报价 `preview_aeef8f70a908` |
| 付款交易 | [`0x17c6662e04ae5952a91fb698a5c0cec1a894802977bf5bf6a0574870183d6ebb`](https://explorer.mec.me/tx/0x17c6662e04ae5952a91fb698a5c0cec1a894802977bf5bf6a0574870183d6ebb)，区块 5643302，`status 0x1` |
| 收据里的 Transfer | owner `0xcc5a…143f` → 新收款地址 `0xaea0…2ab9`，`1000` |
| 过程 | 第一次执行停在 `payment_submitted`（还没进确认边界），同一报价重试后 `delivered`，`verified: true`，交易哈希不变 |
| relayer nonce | 3 → 4 |
| 买方 TestUSD | 4.996000 → 4.995000 |
| 新收款地址 TestUSD | 增加 0.001000 |
| 旧收款地址（relayer） | 0.004000，不变 |

ME ID 核验模块还没接入购买流程（等 Concordium 的 `_identity_guard()` 改动合并后再接），所以这次购买没有经过身份守卫；身份结论是单独查询得到的。

## 2026-12-03 卖方 ME ID 守卫：真实测试网正反向验证

代码：`d1555e0`（守卫接入购买流程）、`86073b2`（ME ID 核验）、本节之后的提交（REST 有限次重试）。守卫在 `me_testnet` 下始终开启。每次报价、首次执行、恢复未付款订单之前，都重新核验收款地址的 ME ID；已经开始付款的订单不再核验。

### 反向：KYC 门槛临时调到 3 级，新购买被拒

私有配置里临时加 `"metaearth_identity": {"min_kyc_level": "KYC_LEVEL_THREE"}`，重启操作页面后由 MCP 智能体购买 CSV 对账服务。

| 项目 | 结果 |
|---|---|
| MCP 报价结果 | `state: identity_refused`，`reason_code: SERVICE_IDENTITY_UNVERIFIED` |
| 身份结论 | `ME_ID_KYC_INSUFFICIENT`：ME ID `2611260361166`，`KYC_LEVEL_TWO` < `KYC_LEVEL_THREE`，2026-12-03 03:37:16 UTC |
| 操作页面 | “卖方 ME ID：Not verified · ME_ID_KYC_INSUFFICIENT · new purchases are refused” |
| 链上 | relayer nonce 4 → 4，买方 4.995000 → 4.995000，收款地址余额不变：**没有广播、没有付款** |

测试后恢复原配置（备份 `configuration.json.bak-before-kyc3-test`），门槛回到默认的 `KYC_LEVEL_TWO`。

### 正向：KYC 2 级，购买经过守卫完成

| 项目 | 值 |
|---|---|
| 报价 | `preview_858a0dea175b`，0.001 TestUSD |
| 付款交易 | [`0xeba86c4fb8a26906635f2cfbfa58bc9f890b7feb6d1e00781f9e5e26bc512faa`](https://explorer.mec.me/tx/0xeba86c4fb8a26906635f2cfbfa58bc9f890b7feb6d1e00781f9e5e26bc512faa)，区块 5643699，`status 0x1` |
| 收据里的 Transfer | owner `0xcc5a…143f` → 收款地址 `0xaea0…2ab9`，`1000` |
| 过程 | 报价和首次执行前都核验通过；之后 4 次停在 `payment_submitted` 的重试**不再核验身份**（付款已开始），第 5 次 `delivered`，`verified: true`，交易哈希不变 |
| relayer nonce | 4 → 5 |
| 买方 TestUSD | 4.995000 → 4.994000 |

### 本次发现的问题

1. **ME REST 节点间歇断开**：`beta-hub-1317` 和 CometBFT 节点在同一台主机上，同样不稳定。正向测试后，页面状态的一次重读失败，卖方短暂显示为 `ME_ID_UNAVAILABLE`。这是按设计拒绝，没有放行。已改为每个 REST 请求在传输失败或非“查不到”的错误时最多尝试 3 次（间隔 0.5 秒、1 秒）。“查不到”和格式错误不重试，重试用尽仍然拒绝。
2. **操作页面启动预检多次失败**：CometBFT 节点大约 6 次请求只成功 1 次，启动按设计失败。连续 5 次探测成功后再启动就能通过。录制前要先做这一步。

## 2026-12-03 演示视频录制用的真实运行

视频里的智能体是 Claude Code，只连接 `clink_node` MCP，内置工具全部禁用。画面是这次真实会话的回放，工具调用和回答原样保留，只缩短了等待时间。

| 项目 | 结果 |
|---|---|
| 第一次报价（04:5x UTC） | ME REST 节点断开，守卫返回 `identity_refused` / `ME_ID_UNAVAILABLE`，没有付款；节点恢复后重跑 |
| 购买 | `preview_97cd9aef0b8c` → `purchase_97cd9aef0b8c`，0.001 TestUSD，`delivered` |
| 付款交易 | [`0xcaffbc726f8224fe4e9aa5bc0db77a92eb4a4f8b298aa03cea84d2858b36d1f5`](https://explorer.mec.me/tx/0xcaffbc726f8224fe4e9aa5bc0db77a92eb4a4f8b298aa03cea84d2858b36d1f5)，区块 5644619，relayer nonce 5；EVM 区块哈希与独立 CometBFT 节点同高度区块哈希一致（`0x54c2631d…5f4d67`） |
| 报告 | 收入 255.00、支出 40.50、净额 214.50 USD，输出哈希 `0xab0031a3…be9bc` |
| 再次读取 | `get_clink_purchase` 返回同一订单、同一交易哈希，没有新付款 |
| 策略外服务 | 现金流预测 `preview_fb0b60e1ae1c`：`confirmation_required` / `RISK_PROVIDER_DENIED`，没有付款 |
| KYC 门槛临时调到 3 级 | 报价返回 `identity_refused`，`ME_ID_KYC_INSUFFICIENT`（`KYC_LEVEL_TWO` < `KYC_LEVEL_THREE`），没有付款；之后恢复配置 |

签名器 nonce 窗口 5–13，本次用掉 5，还剩 6–13。区块浏览器 explorer.mec.me 会屏蔽自动化浏览器，视频里的结算画面改为直接从 ME 的 EVM RPC 和 CometBFT 节点读取的数据。
