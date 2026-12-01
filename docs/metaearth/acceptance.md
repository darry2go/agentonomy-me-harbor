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
