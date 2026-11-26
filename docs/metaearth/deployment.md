# ME 测试网部署指南

适用范围：ME 测试网（Hub EVM，chain ID 400）。部署内容是 `AgentonomyTestUSD`（6 位小数，没有任何价值，不是官方稳定币）和 `AgentonomyBudgetExecutor`。

**这份指南不会动用任何真实资产。** 部署花的是水龙头领来的测试 MEC。按 2026-11-26 的模拟结果，两笔交易一共约 203 万 gas，费用约 0.00000000003 MEC。

## 为什么不能用默认编译配置

ME 的 EVM 早于 Shanghai 升级，不支持 `PUSH0`、`TLOAD`/`TSTORE`、`MCOPY`（见 [feasibility-20261126.md](feasibility-20261126.md)）。所以：

- 必须用 `FOUNDRY_PROFILE=me`（`evm_version = "paris"`），编译产物单独放在 `contracts/out-me/`，不会覆盖 Monad 用的默认产物。
- 部署脚本 `DeployAgentonomyMeTestnet.s.sol` 在发送任何交易前，会逐条检查两个合约的创建字节码。只要出现上面那几条指令，就报 `UnsupportedOpcode` 拒绝执行。用默认配置误跑时，会在发交易前就被拦住。
- 脚本还会检查链 ID 必须是 400，供应量必须大于 0 且不超过 10 亿 TestUSD，部署完再核对代币余额、小数位、符号，以及执行器绑定的代币和链 ID。

## 第 0 步：准备

- 部署钱包：`0xaea0b8fe6db86df1efc16cf249340c1c37732ab9`（对应 `me146st3lndhpklrm7pdneyjdqvrsmhx24egwmavj`），已从水龙头领到 2 MEC。
- 这个钱包同时是 TestUSD 全部供应量的持有人（owner）。演示里给买方钱包分发 TestUSD，就从这里转出。
- **私钥只在你本机的 Foundry 加密 keystore 里。** 不要贴到聊天里，不要写进任何仓库文件，也不要放在环境变量里。

## 第 1 步：把测试钱包私钥导入 Foundry 加密 keystore（你本人操作）

```bash
cast wallet import me-testnet-deployer --interactive
```

按提示粘贴私钥，再设一个 keystore 密码。私钥会被加密保存在 `~/.foundry/keystores/me-testnet-deployer`。确认导入的地址没错：

```bash
cast wallet address --account me-testnet-deployer
```

输出应该是 `0xaea0b8fe6db86df1efc16cf249340c1c37732ab9`（大小写可能不同）。

## 第 2 步：确认余额和 nonce

```bash
cast balance 0xaea0b8fe6db86df1efc16cf249340c1c37732ab9 --rpc-url http://118.175.0.249:8545 --ether
```

```bash
cast nonce 0xaea0b8fe6db86df1efc16cf249340c1c37732ab9 --rpc-url http://118.175.0.249:8545
```

余额应为 2 左右（单位显示为 ETH，实际就是 MEC）。nonce 为 0 时，部署出来的地址会和模拟结果一致。

## 第 3 步：设置部署参数

下面的供应量是 100 万 TestUSD（6 位小数，即 10^12 个最小单位）：

```bash
export CLINK_ME_TESTUSD_OWNER=0xaea0b8fe6db86df1efc16cf249340c1c37732ab9 CLINK_ME_TESTUSD_SUPPLY=1000000000000 CLINK_ME_CHAIN_ID=400
```

## 第 4 步：只模拟，不发送

```bash
cd contracts && CLINK_ME_BROADCAST=true FOUNDRY_PROFILE=me forge script script/DeployAgentonomyMeTestnet.s.sol --rpc-url http://118.175.0.249:8545 --sender 0xaea0b8fe6db86df1efc16cf249340c1c37732ab9
```

看到 `SIMULATION COMPLETE` 就说明模拟通过，这一步不会发出任何交易。如果报 `operation timed out`，是 IP 节点不稳定，重跑一次即可。

## 第 5 步：真实部署（会发出 2 笔交易）

确认第 4 步通过后再执行，仍然在 `contracts` 目录下。会提示输入 keystore 密码：

```bash
CLINK_ME_BROADCAST=true FOUNDRY_PROFILE=me forge script script/DeployAgentonomyMeTestnet.s.sol --rpc-url http://118.175.0.249:8545 --account me-testnet-deployer --sender 0xaea0b8fe6db86df1efc16cf249340c1c37732ab9 --broadcast --slow
```

- `--slow` 会等第一笔交易确认后再发第二笔。
- 交易哈希和合约地址保存在 `contracts/broadcast/DeployAgentonomyMeTestnet.s.sol/400/run-latest.json`。这个文件已被 git 忽略，不会被提交。

**中途超时怎么办：不要直接重跑上面的命令。** 重跑会用新的 nonce 再部署一套合约。正确做法：

1. 先用第 2 步的命令查 nonce：0 表示一笔都没发出去，可以重跑；1 表示 TestUSD 已部署、执行器还没有；2 表示两笔都发出去了。
2. 如果 nonce 是 1 或 2，把原命令末尾加上 `--resume`，让 Foundry 接着处理还没完成的交易，而不是重新部署。
3. 拿不准就先停下，把 `run-latest.json` 里的交易哈希发给我，我帮你查链上状态。

## 第 6 步：独立核验部署结果（只读）

从 `run-latest.json` 取出两个合约地址和两笔交易哈希，回到仓库根目录运行：

```bash
PYTHONPATH=. python3 -m scripts.metaearth.verify_deployment --evm-rpc http://118.175.0.249:8545 --cometbft-rpc https://beta-hub-26657.explorer-testnet.me --owner 0xaea0b8fe6db86df1efc16cf249340c1c37732ab9 --supply 1000000000000 --token <TestUSD地址> --executor <执行器地址> --token-tx <TestUSD部署交易哈希> --executor-tx <执行器部署交易哈希>
```

这个脚本**不签名、不发交易**，会检查：

- 两笔部署交易在 EVM 收据和独立的 CometBFT 节点上都成功，区块哈希一致，而且区块已有正式的 commit；
- 收据里创建出来的合约地址就是填进去的地址；
- 两个合约的链上代码都不含 ME 不支持的指令；
- TestUSD 的符号是 `TestUSD`、6 位小数，总供应量和 owner 余额都等于 `--supply`；
- 执行器绑定的是这个 TestUSD 和链 400，EIP-712 的 `DOMAIN_SEPARATOR` 和用执行器自身地址算出来的值一致。

输出 `"status": "verified"` 才算部署完成。`"pending"` 表示交易还没被 CometBFT 节点索引或还没有正式 commit，等几秒再跑。其他任何结果都要停下来排查。

## 第 7 步：记录证据

把第 6 步输出的 JSON、两个合约地址和 explorer 链接（https://explorer.mec.me ）写进 `docs/metaearth/acceptance.md`。这些就是提交作品时“执行记录”一栏要用的链上记录。
