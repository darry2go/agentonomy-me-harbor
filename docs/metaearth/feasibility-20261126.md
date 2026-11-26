# ME 测试网可行性验证（第一周）

日期：2026-11-26 · 分支：`metaearth-hackathon`

所有检查都是**只读**的：用 `eth_call`、`eth_estimateGas` 和公开的 REST/RPC 查询，没有发交易、没有用私钥、没有花测试币。探测用的合约和脚本放在临时目录，没有进仓库。

## 结论速览

| 项目 | 结论 | 对方案的影响 |
|---|---|---|
| EVM 版本 | **低于 Shanghai**，不支持 `PUSH0`、`TSTORE`/`TLOAD`、`MCOPY`、`BLOBBASEFEE`，支持 London 的 `BASEFEE` | ME 部署必须用 `evm_version = "paris"` 编译 |
| 合约部署 | paris 编译的 `AgentonomyTestUSD` 和 `AgentonomyBudgetExecutor` 在一次 `eth_call` 里部署成功，`EXECUTION_CHAIN_ID` 读回 400 | 合约代码不用改；两个合约一起部署大约需要 2.65M gas |
| `AgentonomyFaucetUSD` | 构造函数报错 `UnsupportedChain(400)`，因为只允许 10143 和 31337 | ME 上要么用 `AgentonomyTestUSD`，要么给 Faucet 加 ME 的链 ID（要改合约和测试） |
| 预编译 | `ecrecover`（0x01）、`sha256`（0x02）结果正确 | EIP-712 签名验证可以照常工作 |
| 第二个数据源 | HTTPS beta 节点是**另一个独立节点**（不同 node ID，部署在 AWS 新加坡），和 IP 节点在同一条链上、高度同步 | P0-3 采用方案 A，可行 |
| 区块哈希 | **EVM 区块哈希 = CometBFT 区块哈希**（实测高度 5522870 和 5522503 都一致） | watcher 可以直接拿 EVM 收据里的 blockHash 去 CometBFT 节点核对 |
| EVM 交易核对 | 同一笔 EVM 交易，在 IP 节点的 `eth_getTransactionReceipt` 和 beta 节点的 `tx_search` 里，高度、区块哈希、成功状态、日志（合约地址、topics）都一致 | 两个独立来源交叉核对的设计可以原样保留 |
| ME ID 查询 | REST 接口可用，返回结构清楚（见下） | P0-5 可以直接调 REST，不需要 SDK |
| EVM 地址 ↔ `me1` 地址 | 同一组 20 字节，换个 bech32 前缀（`me`）就行。实测 EVM 发送方地址转成 `me1` 后，链上账户存在且有交易记录 | 收款 EVM 地址可以直接换算成 `me1` 地址去查 ME ID |
| 水龙头 | 页面数据里还留着 11/13 结束的维护公告；领取要邮箱验证码，还有 Cloudflare 人机验证 | **必须由人手动领取**，没法脚本化 |
| IP 节点稳定性 | 测试中 `http://118.175.0.249:8545` 偶尔返回空响应 | RPC 客户端要有重试；空响应按“未知”处理，不能当成失败或成功 |

## 测试钱包实测（领取水龙头和 Testnet ME ID 之后）

- 钱包：`0xaea0b8fe6db86df1efc16cf249340c1c37732ab9`，对应 `me146st3lndhpklrm7pdneyjdqvrsmhx24egwmavj`。
- 余额：bank 里是 `200000000 umec`，EVM 的 `eth_getBalance` 是 `2 × 10^18` wei，**两边都是 2 MEC**。
- 精度：`umec` 的 denom metadata 里 MEC 的 exponent 是 **8**，不是之前写的 6。EVM 的 `evm_denom` 是 `umec`，1 umec = 10^10 wei。
- Testnet ME ID：DID `2611260361166`，`DID_STATUS_ACTIVE`，**`KYC_LEVEL_ONE`**，`regionId` 是 `me_earth`。这个钱包是 DID 的**主地址**，不是子账户，所以 `QuerySubAccountDidResponse` 查它会返回 code 13。
- 推论：水龙头发的测试网 ME ID 是 1 级，进阶认证应该是更高的等级。守卫的门槛要做成可配置的，测试网演示时可能要临时放宽到 1 级，并在演示里如实说明。
- 主网抽查：最早的 3500 个 DID 里，3498 个是 `KYC_LEVEL_TWO`，只有 2 个是 `KYC_LEVEL_ONE`。两名刚注册的队员在主网上都是 `KYC_LEVEL_ONE`。这是“进阶认证 = 2 级”的旁证，但还没拿到官方确认。
- 守卫的查询顺序要覆盖两种绑定方式：先按主地址查（`/metaearth/kyc/DID`），查不到再按子账户查。

## 接口细节

### EVM

- JSON-RPC：`http://118.175.0.249:8545`，`eth_chainId` = `0x190`（400），`net_version` = `400`。
- `baseFeePerGas` = 7 wei，`eth_maxPriorityFeePerGas` = 0，区块 gas 上限 `0xffffffff`。
- 支持 `finalized` 区块标签，返回的高度和最新块几乎一样（CometBFT 即时终局）。
- `eth_call` **不支持 state override**（第三个参数被忽略）。

### CometBFT 和 Cosmos REST（第二数据源）

| 用途 | 地址 |
|---|---|
| CometBFT RPC | `https://beta-hub-26657.explorer-testnet.me`（chain `mechain_400-1`） |
| Cosmos REST | `https://beta-hub-1317.explorer-testnet.me` |
| 按 EVM 交易哈希查 | `/tx_search?query="ethereum_tx.ethereumTxHash='0x…'"`，结果里的 `tx_log` 事件带完整的 EVM 日志 |
| 按高度查区块 | `/block?height=h`，`block_id.hash` 等于 EVM 的 blockHash（大小写不同，要统一） |

### ME ID（`metaearth.did` 和 `metaearth.kyc` 模块，来源：`openmetaearth/me-hub` 的 proto）

| 查询 | REST 路径 | 参数 |
|---|---|---|
| 按主地址查 DID | `/metaearth/kyc/DID` | `address=me1…` |
| **按子账户查 DID** | `/metaearth/kyc/QuerySubAccountDidResponse` | `sub_account=me1…`（路径名就是这样，不是笔误） |
| 按 DID 查信息 | `/metaearth/did/didInfo` | `did=…` |
| KYC 凭证 | `/metaearth/kyc/KYC` | `did=…` |

返回的 `DidInfo`：

```json
{"did":"1788228745701","address":"me1q6r9…","status":"DID_STATUS_ACTIVE",
 "regionId":"chn","kycLevel":"KYC_LEVEL_TWO","sub_account":"me1ya7x…"}
```

- `kycLevel` 枚举从 `KYC_LEVEL_NONE` 到 `KYC_LEVEL_FIVE`。抽查测试网前 253 个 DID，只出现 `ONE`（92 个）和 `TWO`（161 个）。**“进阶认证”很可能对应 `KYC_LEVEL_TWO`，还没确认**，等队员认证完，查一下自己的等级就知道了。
- **每个 DID 只有一个 `sub_account`**。所以服务方的收款 EVM 地址必须正好是它 ME ID 下的那个子账户。
- **查不到时返回 HTTP 500**，body 是 `{"code":13,"message":"did not found"}`，不是 404。客户端要把“查不到（code 13）”和“网络或服务出错”分开：前者判定为未绑定，后者判定为无法核验。两种情况都拒绝新购买，但错误码要不同。
- 测试网的 KYC 凭证内容（`hash`、`uri`）明显是测试数据，**守卫只看 `DidInfo` 的 `status` 和 `kycLevel`**，不依赖凭证内容。

## 对实施方案的调整

1. **P0-4 部署：** 确定用 `paris`；ME 部署用 `AgentonomyTestUSD`，不用 `AgentonomyFaucetUSD`。
2. **P0-2 终局规则：** 判定方法细化为三步：
   - EVM 收据成功，且高度 ≤ `finalized`；
   - 在 beta CometBFT 节点上，同一高度的区块哈希一致；
   - 在 beta 节点上用 `tx_search` 按 EVM 交易哈希查到这笔交易，`code == 0`，`tx_log` 里的执行器事件和代币 Transfer 事件和 EVM 收据一致。
3. **P0-3 第二数据源：** 采用方案 A。`me_testnet` 的配置项从“两个 EVM RPC”改成“一个 EVM RPC 加一个 CometBFT RPC”，这样 `BudgetNetworkConfig` 的校验也要相应调整。
4. **P0-5 ME ID 守卫：** 流程是 收款 EVM 地址 → 换算成 `me1` → 调 `QuerySubAccountDidResponse` → 检查 `status == DID_STATUS_ACTIVE` 且 `kycLevel` 达到门槛。最低等级先配成 `KYC_LEVEL_TWO`，等确认后再定。
5. **运营准备：** 需要一个测试部署钱包。先手动从水龙头往它的 `me1` 地址领 MEC，再由服务方用自己的 ME ID 执行 `bindSubAccount`，把收款地址挂上去。

## 还没验证的

- 真实发一笔交易，包括部署、授权、执行。这一步需要领到测试 MEC 之后才能做。
- ethermint 对 `--legacy` 交易和 EIP-1559 交易的处理。只读的 `eth_estimateGas` 已经通过，真实广播还没试。
- `bindSubAccount` 的实际操作流程，以及 ME Pass App 能不能完成这一步。
- “进阶认证”对应的 `kycLevel`。
