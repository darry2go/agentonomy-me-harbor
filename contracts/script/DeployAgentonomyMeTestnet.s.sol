// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.24;

import {AgentonomyBudgetExecutor} from "../src/AgentonomyBudgetExecutor.sol";
import {AgentonomyTestUSD} from "../src/AgentonomyTestUSD.sol";

interface MeDeployVm {
    function envAddress(string calldata key) external returns (address);
    function envOr(string calldata key, bool defaultValue) external returns (bool);
    function envUint(string calldata key) external returns (uint256);
    function startBroadcast() external;
    function stopBroadcast() external;
}

/// @notice Deploys a no-value TestUSD and the budget executor to ME testnet (chain 400) only.
/// @dev Build with FOUNDRY_PROFILE=me: ME's EVM predates Shanghai, so the script refuses
///      creation code containing PUSH0, TLOAD, TSTORE or MCOPY before anything is sent.
///      Dry-run is the default. CLINK_ME_BROADCAST=true plus Foundry's --broadcast is required
///      to send; no private key is read by this script.
contract DeployAgentonomyMeTestnet {
    MeDeployVm internal constant vm = MeDeployVm(address(uint160(uint256(keccak256("hevm cheat code")))));

    uint256 public constant ME_TESTNET_CHAIN_ID = 400;
    /// @dev 1,000,000,000 TestUSD (6 decimals): a demo ceiling, not a value claim.
    uint256 public constant MAX_SUPPLY = 1_000_000_000_000_000;

    error WrongChain();
    error InvalidSupply();
    error UnsupportedOpcode();
    error DeploymentMismatch();

    event MeTestnetDeployed(address indexed token, address indexed executor, address indexed owner, uint256 supply);

    function run() external returns (AgentonomyTestUSD token, AgentonomyBudgetExecutor executor) {
        if (
            !_preShanghaiOnly(type(AgentonomyTestUSD).creationCode)
                || !_preShanghaiOnly(type(AgentonomyBudgetExecutor).creationCode)
        ) revert UnsupportedOpcode();
        return _deploy(
            vm.envAddress("CLINK_ME_TESTUSD_OWNER"),
            vm.envUint("CLINK_ME_TESTUSD_SUPPLY"),
            vm.envUint("CLINK_ME_CHAIN_ID"),
            vm.envOr("CLINK_ME_BROADCAST", false)
        );
    }

    function _deploy(address owner, uint256 supply, uint256 configuredChainId, bool broadcast)
        internal
        returns (AgentonomyTestUSD token, AgentonomyBudgetExecutor executor)
    {
        if (configuredChainId != ME_TESTNET_CHAIN_ID || block.chainid != ME_TESTNET_CHAIN_ID) revert WrongChain();
        if (owner == address(0) || supply == 0 || supply > MAX_SUPPLY) revert InvalidSupply();

        if (broadcast) vm.startBroadcast();
        token = new AgentonomyTestUSD(owner, supply);
        executor = new AgentonomyBudgetExecutor(address(token));
        if (broadcast) vm.stopBroadcast();

        if (
            token.balanceOf(owner) != supply || token.decimals() != 6
                || keccak256(bytes(token.symbol())) != keccak256("TestUSD") || executor.TOKEN() != address(token)
                || executor.EXECUTION_CHAIN_ID() != ME_TESTNET_CHAIN_ID
        ) revert DeploymentMismatch();
        emit MeTestnetDeployed(address(token), address(executor), owner, supply);
    }

    /// @dev Walks opcodes (skipping PUSH immediates) up to the CBOR metadata trailer, whose
    ///      length is the final two bytes; the trailer is never executed.
    function _preShanghaiOnly(bytes memory code) internal pure returns (bool) {
        if (code.length < 2) return false;
        uint256 metadata = (uint256(uint8(code[code.length - 2])) << 8) | uint8(code[code.length - 1]);
        if (metadata + 2 > code.length) return false;
        uint256 end = code.length - metadata - 2;
        for (uint256 i = 0; i < end; i++) {
            uint8 op = uint8(code[i]);
            if (op >= 0x5c && op <= 0x5f) return false;
            if (op >= 0x60 && op <= 0x7f) i += op - 0x5f;
        }
        return true;
    }
}
