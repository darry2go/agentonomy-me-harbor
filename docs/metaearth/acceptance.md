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
