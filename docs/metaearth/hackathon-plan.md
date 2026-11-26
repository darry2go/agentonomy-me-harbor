# Meta Earth HARBOR 黑客松：接入方案

起草日期：2026-11-26 · 状态：草案，尚未实施

> 第一周可行性验证已完成，结果和对本方案的调整见 [feasibility-20261126.md](feasibility-20261126.md)。要点：ME 部署必须用 `paris` 编译；`AgentonomyFaucetUSD` 不能部署到 ME；P0-3 方案 A 可行。

## 1. 目标与结论

在 **2026-12-21 15:59 UTC**（北京时间 23:59）之前，把 ME Network 测试网接入 Agentonomy，作为**结算层和身份层**参赛。报 **“AI 与信任基础设施”赛道**。

做法是**把现有的 EVM 结算栈原样搬到 ME 测试网 Hub 的 EVM 上，再加一个 ME ID/KYC 身份守卫**。原因有三个：

- 官方要求“至少一项可体验的核心功能运行在 ME Network 上”，并且要附上合约、交易或调用记录。ME 测试网 Hub 内置 ethermint EVM（chain ID 400），现有的 `AgentonomyBudgetExecutor`、EIP-712 授权、relayer 和 watcher 都能复用，不需要重写合约。
- 评分里“ME 应用”占 25%。只部署一个合约是浅层接入。**用 ME 结算，再用 ME ID 背书服务方**，结算和身份两层都用到 ME，叙述也和赛道主题（可验证身份与 AI 智能体）一致。
- RollApp 接入 Hub 要等 ME 团队加白名单，时间不可控。Hub EVM 加 Cosmos 原生模块查询，不需要任何人审批。

**只评本次新增的内容。** 规则允许用已有项目参赛，但评审只看黑客松期间的新增部分，并要求用 commit 记录标清楚。所以所有 ME 相关改动都放在新分支上，在提交说明里列出起始 commit。

## 2. 开工前要确认的事（11/26–11/27）

| # | 事项 | 负责人 | 说明 |
|---|---|---|---|
| 0.1 | 确定 2–5 名队员 | 用户 | 单人不能报名 |
| 0.2 | **全员完成 ME ID 进阶认证** | 全体队员 | 很可能是 ME Pass App 里的实名 KYC（证件加人脸）。这一点来自非官方文章，尚未核实。**最先做** |
| 0.3 | 队长用 Google 账号提交报名表，并**保存编辑链接** | 队长 | 截止 **2026-11-27 15:59 UTC**。报名信息在截止前可以修改，先占住名额 |
| 0.4 | 确认这页是台湾区还是全球区，以及有没有地区限制 | 用户 | 页面是 zh-TW 版，写着“已参加台湾区的团队也可以报全球区，但要提交不同作品” |
| 0.5 | 核对和 Concordium（12-09 截止）、Monad 等提交有没有独家参赛条款 | 用户 | 草稿在 `submission/` |
| 0.6 | 从水龙头领测试 MEC 和 Testnet ME ID | 运营方 | https://www.mec.me/en-US/faucet ；11 月初挂着维护公告，现在能不能用还没确认 |
| 0.7 | 加入官方社群，看 11/23 Workshop 的回放 | 开发 | 提交入口会在社群里公布 |
| 0.8 | 新建 `metaearth-hackathon` 分支 | 开发 | 不要直接在 `main` 上改 |

## 3. 已核实的 ME Network 事实

来源：官方 GitHub https://github.com/openmetaearth （`me-docs`、`meta-earth-js-sdk`、`meta-earth-python-sdk`、`me-hub`、`openroll`）、文档 https://docs.mec.me ，以及 2026-11-26 对测试网接口的只读查询。

| 项目 | 测试网取值 |
|---|---|
| 架构 | Cosmos SDK，沿用 Dymension 架构：ME Hub 负责结算，RollApp 负责执行，另有 ME DA（Celestia fork）。共识是 CometBFT 0.37 |
| Hub Cosmos chain ID | `mechain_400-1` |
| **Hub EVM chain ID** | **400**（`eth_chainId` 返回 `0x190`，2026-11-26 核实） |
| EVM JSON-RPC | `http://118.175.0.249:8545`（裸 IP 加 HTTP，SDK 的默认值） |
| Cosmos REST / RPC / gRPC | `:1317` / `:26657` / `:9090`，主机同上 |
| HTTPS beta 节点 | `https://beta-hub-26657.explorer-testnet.me`，另有 1317 和 9090 对应的主机 |
| 浏览器 | https://explorer.mec.me |
| 原生代币 | MEC，最小单位 `umec`，**1 MEC = 10^8 umec**（链上 denom metadata 的 exponent 是 8，2026-11-26 核实）。EVM 里 1 umec = 10^10 wei，所以 EVM 余额按 18 位小数显示的正好是 MEC。地址前缀 `me1` |
| 稳定币 | **测试网上没有 USDT 或 USDC**，需要自己部署测试代币 |
| `finalized` 区块标签 | 支持（2026-11-26 核实）。CometBFT 是即时终局 |

还有几条关键事实：

- **ME ID** 是链上 DID（数字，例如 `5010874248025`），通过 `metaearth.did` 和 `metaearth.kyc` 模块和 `me1` 地址绑定，带 `kycLevel` 和 `regionId`。
- JS SDK 提供 `getMeIdByAddress`、`getMeIdByDid`、`getMeIdBySubAccount` 和 `bindSubAccount`。`bindSubAccount` 用 `MsgCreateSubAccount` 把一个由 ETH 密钥派生的子账户挂到 ME ID 下。**这是把 EVM 收款地址和 ME ID 关联起来的关键。**
- JS SDK 没有发布到 npm，要从 GitHub 安装。Python SDK 是 development preview（Python 3.11+）。所以身份查询**直接调 Cosmos REST**，不依赖 SDK。
- 签名方式是 Cosmos `SIGN_MODE_DIRECT`，或 ethermint 的 `ethsecp256k1`。我们合约里的 EIP-712 是在 EVM 内用 `ecrecover` 验证的，**和链本身的签名方式无关**。
- 主网的 EVM RPC 和 EVM chain ID **没有公开**。
- RollApp 接入 Hub 需要白名单，主网 sequencer 要质押 10,000 MEC。**本次不做。**

## 4. 需要改什么

现有 EVM 栈是按链参数化的，绑定 Monad 的地方只有下面几处：

- [budget_network.py:57](../../agentonomy_commerce/budget_network.py)：模式只允许 `local_anvil` 和 `monad_testnet`，并硬编码了 chain ID 10143。
- [budget_watcher.py:279](../../apps/facilitator/budget_watcher.py)：终局规则只认 `local` 和 `monad_verified`。
- [erc8004.py:257](../../agentonomy_commerce/erc8004.py)：ERC-8004 注册表的实现地址只固定了 Monad。
- [hosted_service.py:419](../../examples/monad_commerce/hosted_service.py)：`_identity_guard()` 要求服务方有通过验证的 ERC-8004 身份。

## 5. 范围与分级

### P0：必须完成（交付门槛）

**P0-1 · 增加 `me_testnet` 网络模式**

- `BudgetNetworkConfig` 增加 `me_testnet`，固定 chain ID 400。和 Monad 一样，没有隐式默认值，配置缺失就启动失败。
- 两个 RPC 必须是不同主机（规则见 P0-3）。
- 先写失败的测试：chain ID 不对、模式没写、两个 RPC 主机相同，都要被拒。

**P0-2 · CometBFT 终局规则**

- `budget_watcher` 增加 `finality.kind == "me_cometbft"`，只在 chain ID 400 时接受。Monad 的 `monad_verified` 规则保持不变。
- 判定条件：收据所在区块高度 ≤ EVM `finalized` 高度，**而且**通过 Cosmos RPC `/block?height=h` 独立确认这个高度已提交（commit 存在），区块里的交易和 EVM 收据一致。
- 超时、收据缺失、两个来源不一致，一律保持 pending，不能判定为失败，也不能换一条结算通道。
- 先写失败的测试，覆盖“EVM 说已终局、但 Cosmos 端查不到提交”这一类分歧。

**P0-3 · 第二个独立数据源（需要决策）**

现有设计要求两个不同主机的 RPC 结果一致。ME 目前只公开了一个 EVM RPC。三个选项：

| 选项 | 做法 | 评价 |
|---|---|---|
| A（推荐） | EVM RPC（118.175.0.249:8545）加 HTTPS beta 的 Cosmos RPC（`beta-hub-26657…`）做交叉核对 | 两个不同的主机、两种协议，不需要额外的基础设施。先确认 beta 节点和 8545 是同一条链、高度同步 |
| B | 自己跑一个 ME 测试网全节点 | 独立性最强，但同步时间和运维成本不可控 |
| C | 再找一个公开的 EVM RPC | 目前没找到 |

不论选哪个，watcher 都要校验两边的 chain ID 和创世信息一致。

**P0-4 · 部署合约到 ME 测试网**

- 用 Foundry 部署 `AgentonomyTestUSD`（或 `AgentonomyFaucetUSD`）和 `AgentonomyBudgetExecutor` 到 chain ID 400。
- **EVM 版本：** `foundry.toml` 用的是 `solc 0.8.24`，默认目标是 `cancun`，会生成 `PUSH0`/`MCOPY` 等新指令。ME 用的 ethermint 支持到哪个硬分叉还不清楚。先在测试网上部署一个最小合约试一下；不支持就为 ME 单独建一个 profile，`evm_version = "paris"`，**不要改默认 profile**，以免影响 Monad 的部署和测试。
- ethermint 可能需要 `--legacy`（不走 EIP-1559）。测试网 baseFee 很低，问题不大。
- 部署地址、交易哈希和 explorer 链接写进 `docs/metaearth/acceptance.md`。
- **自部署的 TestUSD 不是官方稳定币**，所有页面和文档都要如实标注。

**P0-5 · ME ID 身份守卫**，新建 `agentonomy_commerce/metaearth_identity.py`

- `MetaEarthIdentityConfig`：network 固定为 `testnet`、Cosmos REST 地址、超时、要求的最低 `kycLevel`、服务方的 `me1` 地址和预期的 ME ID。
- `verify_service_identity()` 返回结构化结论：`verified`、`me_id`、`me1_address`、`kyc_level`、`region_id`、`bound_evm_address`、`observed_at`、`source`。
- 判定条件：ME ID 存在且有效；`kycLevel` 达到门槛；收款 EVM 地址（`scope.network.payee`）是这个 ME ID 下的子账户。任何一项不符都**判定失败**，不降级放行。
- 接入方式：`_service_identity()` 增加 `metaearth` 子对象；`me_testnet` 模式下，`_identity_guard()` 改用 ME ID 结论代替 ERC-8004（ME 上没有部署 ERC-8004 注册表）。
- **已付款订单的恢复不受影响**，沿用现有“存在已验证的 gate proof 就跳过守卫”的规则，保证已付款的订单永远能取回结果。
- REST 超时或出错时，**拒绝新购买并返回明确的错误码**，不默认通过。
- 测试只用本地 fixture 和假的 HTTP 传输，不连真实测试网。
- 运营操作：用服务方的 ME ID 执行一次 `bindSubAccount`，把收款 EVM 地址挂上去。签名私钥**不能落盘，也不能进仓库**。

**P0-6 · MCP 工具和状态展示**

- `search_clink_services`、`get_clink_service_details` 和 `status` 的结果里带上 `metaearth_identity` 字段（ME ID、KYC 等级、核验时间）。
- 所有公开的能力响应如实申报：`network: me_testnet`、`real_funds: false`，资产是自部署的测试代币。

**P0-7 · 公开部署与端到端彩排**

- 在一个干净的 Agent 客户端里完整跑一遍：查服务身份 → 预览 → 小额 TestUSD 购买 → 链上结算 → 交付 → 评估。
- 反向验证：ME ID 换成没绑定的、或者 KYC 等级不够的，新购买必须被拒（本地测试加一次线上演示）。
- 证据写进 `docs/metaearth/acceptance.md`：合约部署、grant、购买交易的 explorer 链接，以及 ME ID 绑定交易。

### P1：加分项（12/12 前开工才做）

- **P1-1 买方也核验 ME ID：** Core 做设备绑定时，可以选择记录用户的 ME ID 和 KYC 等级，作为“这个 Agent 背后有真人负责”的问责证据。**只用于问责，不替代 EIP-712 签名授权**，也不引入新的付款签名。
- **P1-2 审计凭证上链：** 每笔购买的审计记录哈希（订单、报价、收据、身份结论）写进 ME 上一个只追加的存证合约。对应赛道里的“AI 内容溯源与存证”，评审也能在 explorer 上看到。
- **P1-3 地区合规：** 利用 ME ID 的 `regionId`，在 Core 的策略里支持按地区限制服务。只增加新的拒绝条件，不放宽现有风控。

### P2：可选

- **RollApp：** 拿到白名单后，可以给 Agentonomy 部署一个专属 RollApp（自带 EVM），在 Hub 上登记。时间不可控，只写进上线计划。

## 6. 时间表

| 日期 | 工作 | 产出 |
|---|---|---|
| 11/26–11/27 | 第 2 节全部，尤其是全员 KYC 和报名 | 报名完成；保存编辑链接 |
| 11/28–11/30 | 领测试 MEC；试部署最小合约，确认 EVM 版本；决定 P0-3 的方案 | 测试网部署可行性结论 |
| 12/01–12/04 | P0-1、P0-2、P0-3：先写失败的测试，再实现 | `make test-commerce` 和 Monad 回归测试通过 |
| 12/05–12/07 | P0-4 测试网部署；运营方完成 `bindSubAccount` | explorer 链接 |
| 12/08–12/11 | P0-5、P0-6 身份守卫和 MCP 字段 | 本地端到端测试通过；GitNexus 影响分析记录 |
| 12/12–12/15 | P0-7 公开彩排；有余力就做 P1-2 | `docs/metaearth/acceptance.md` |
| 12/16–12/18 | P1（按进度取舍）；冻结代码 | 最终 commit |
| 12/18–12/19 | 录 3–5 分钟英文 Demo 视频，写英文项目说明 | 提交材料齐全 |
| **12/20** | **提前一天提交** | 提交成功的截图，保存编辑链接 |

和 Concordium（12/09 截止）的时间重叠主要在 12/01–12/08。如果两边同时做，ME 的 P0-1 到 P0-3 不涉及 Concordium 的代码，可以并行；P0-5 和 Concordium 的 P0-3 都要改 `_identity_guard()`，**要避免两个分支同时改同一个函数**，先合并 Concordium 的改动再做。

## 7. 开发规范要求（AGENTS.md）

- 修改 `BudgetNetworkConfig`、`budget_watcher` 的终局校验、`_identity_guard`、`_service_identity` 之前，**先跑 GitNexus impact**；提交前跑 detect-changes。
- 每个行为改动都**先写失败的测试**。测试不连 ME 测试网、Monad 或任何线上系统；真实网络调用只放在彩排脚本里。
- 至少跑 `make test-commerce` 和 Monad 相关的回归测试，确认 `monad_testnet` 的行为没有变化。
- 身份核验失败只能让新购买被拒，**绝不能**导致重复扣款，也不能把真实失败变成模拟成功。
- 不提交钱包私钥、种子短语、MPC 分片、运行时状态或部署凭据。

## 8. 提交材料对照

| 官方要求 | 对应内容 |
|---|---|
| 项目说明（英文） | 目标用户：让 AI Agent 代为采购服务的个人和开发者。解决的问题：Agent 付钱时，钱花在哪、花多少、谁负责。ME 接入方式：Hub EVM 上的预算执行合约负责结算，ME ID/KYC 背书服务方 |
| 代码仓库 | 仓库链接、最终 commit、运行说明。私有仓库要给评审开放权限 |
| 3–5 分钟 Demo 视频 | 英文讲解或英文字幕：ME ID 核验 → 预算内购买 → 链上结算 → 交付 → 未认证的服务被拒 |
| 体验方式 | 公开的托管站点，或本地运行说明 |
| 执行记录 | P0-4 和 P0-7 的合约、交易链接（explorer.mec.me），以及 ME ID 绑定交易 |

评审五项标准的对应关系：

- **技术实现（30%）**：沿用经过 Monad 公开测试网验证的状态机，幂等、可恢复、已付款订单不会重复扣款。
- **ME 应用（25%）**：结算用 Hub EVM，身份用 ME ID/KYC 模块，做 P1-2 还会加上链上存证。
- **产品价值（20%）**：Agent 自主消费时的额度控制和问责。
- **创新程度（15%）**：用链上 KYC 身份为 AI Agent 商业交易背书。
- **用户体验（10%）**：Agent 在额度内无需逐笔确认，超额或身份不符时明确拒绝。

## 9. 风险

| 风险 | 应对 |
|---|---|
| 全员 KYC 来不及在 11/27 完成 | 今天就开始；先提交报名表占名额，确认认证能不能在截止后补 |
| 测试网接口是裸 IP 加 HTTP，地址可能变 | 地址全部放配置，不写死；在社群确认有没有稳定的域名 |
| 水龙头不能用 | 在社群申请测试 MEC |
| ME 的 EVM 不支持 Cancun 指令 | 为 ME 单独建 `paris` profile，不改默认 profile |
| 只有一个公开的 EVM RPC | P0-3 方案 A；不行再考虑自己跑节点 |
| `bindSubAccount` 和 KMS 管理的收款密钥不好配合 | 改用单独的运营收款地址，在项目说明里说明清楚 |
| ME ID 的 REST 接口或模块字段和文档不一致 | 第一周先手动查询一次，确认真实的返回结构，再写 fixture |
| 和其他黑客松的独家参赛条款冲突 | 第 2 节先确认，冲突就放弃其中一个 |
| 时间不够 | 只交 P0，P1 和 P2 写进上线计划 |
