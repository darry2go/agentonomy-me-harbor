// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.24;

interface MeDeployTestVm {
    function chainId(uint256 newChainId) external;
    function expectRevert(bytes4 selector) external;
}

import {DeployAgentonomyMeTestnet} from "../script/DeployAgentonomyMeTestnet.s.sol";
import {AgentonomyBudgetExecutor} from "../src/AgentonomyBudgetExecutor.sol";
import {AgentonomyTestUSD} from "../src/AgentonomyTestUSD.sol";

contract DeployAgentonomyMeTestnetHarness is DeployAgentonomyMeTestnet {
    function deployChecked(address owner, uint256 supply, uint256 configuredChainId)
        external
        returns (AgentonomyTestUSD, AgentonomyBudgetExecutor)
    {
        return _deploy(owner, supply, configuredChainId, false);
    }

    function opcodesSupported(bytes memory code) external pure returns (bool) {
        return _preShanghaiOnly(code);
    }
}

contract DeployAgentonomyMeTestnetTest {
    MeDeployTestVm internal constant vm = MeDeployTestVm(address(uint160(uint256(keccak256("hevm cheat code")))));
    uint256 internal constant ME_CHAIN_ID = 400;
    address internal constant OWNER = address(0xA11CE);
    DeployAgentonomyMeTestnetHarness internal harness;

    function setUp() public {
        vm.chainId(ME_CHAIN_ID);
        harness = new DeployAgentonomyMeTestnetHarness();
    }

    function test_deploysTestUsdAndExecutorBoundToMeChain() public {
        (AgentonomyTestUSD token, AgentonomyBudgetExecutor executor) =
            harness.deployChecked(OWNER, 1_000_000_000_000, ME_CHAIN_ID);
        require(token.balanceOf(OWNER) == 1_000_000_000_000, "owner holds supply");
        require(token.decimals() == 6, "six decimals");
        require(executor.TOKEN() == address(token), "executor bound to token");
        require(executor.EXECUTION_CHAIN_ID() == ME_CHAIN_ID, "executor bound to chain 400");
    }

    function test_refusesAnyOtherChain() public {
        vm.chainId(10_143);
        vm.expectRevert(DeployAgentonomyMeTestnet.WrongChain.selector);
        harness.deployChecked(OWNER, 1_000_000, 10_143);

        vm.chainId(ME_CHAIN_ID);
        vm.expectRevert(DeployAgentonomyMeTestnet.WrongChain.selector);
        harness.deployChecked(OWNER, 1_000_000, 10_143);
    }

    function test_refusesMissingOwnerOrUnboundedSupply() public {
        vm.expectRevert(DeployAgentonomyMeTestnet.InvalidSupply.selector);
        harness.deployChecked(address(0), 1_000_000, ME_CHAIN_ID);
        vm.expectRevert(DeployAgentonomyMeTestnet.InvalidSupply.selector);
        harness.deployChecked(OWNER, 0, ME_CHAIN_ID);
        vm.expectRevert(DeployAgentonomyMeTestnet.InvalidSupply.selector);
        harness.deployChecked(OWNER, 1_000_000_000_000_001, ME_CHAIN_ID);
    }

    // ME's EVM predates Shanghai: PUSH0 (0x5f), TLOAD/TSTORE (0x5c/0x5d) and MCOPY (0x5e) revert.
    function test_opcodeGuardRejectsPostParisOpcodes() public view {
        bytes memory trailer = hex"a164736f6c6343000818000a";
        require(harness.opcodesSupported(bytes.concat(hex"6080604052", trailer)), "paris code accepted");
        require(!harness.opcodesSupported(bytes.concat(hex"5f5f", trailer)), "PUSH0 rejected");
        require(!harness.opcodesSupported(bytes.concat(hex"60015c", trailer)), "TLOAD rejected");
        require(!harness.opcodesSupported(bytes.concat(hex"600160005d", trailer)), "TSTORE rejected");
        require(!harness.opcodesSupported(bytes.concat(hex"5e", trailer)), "MCOPY rejected");
    }

    function test_opcodeGuardSkipsPushDataAndMetadata() public view {
        // 0x5f inside PUSH2 immediate data is data, not an opcode.
        bytes memory trailer = hex"a164736f6c6343000818000a";
        require(harness.opcodesSupported(bytes.concat(hex"615f5f00", trailer)), "push data skipped");
        // The CBOR metadata trailer may contain 0x5f-0x5e bytes; it is never executed.
        require(harness.opcodesSupported(hex"00a1645f5e5c5d0006"), "metadata skipped");
        require(!harness.opcodesSupported(hex""), "empty code rejected");
    }
}
