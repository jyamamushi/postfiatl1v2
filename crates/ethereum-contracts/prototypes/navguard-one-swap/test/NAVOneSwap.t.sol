// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity 0.8.26;

import {Test, Vm} from "forge-std/Test.sol";
import {MockERC20} from "solmate/src/test/utils/mocks/MockERC20.sol";
import {PoolManager} from "v4-core/src/PoolManager.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {Hooks} from "v4-core/src/libraries/Hooks.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {TickMath} from "v4-core/src/libraries/TickMath.sol";
import {PoolModifyLiquidityTest} from "v4-core/src/test/PoolModifyLiquidityTest.sol";
import {PoolSwapTest} from "v4-core/src/test/PoolSwapTest.sol";
import {BalanceDelta} from "v4-core/src/types/BalanceDelta.sol";
import {Currency} from "v4-core/src/types/Currency.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {NAVGuardHook} from "navguard/NAVGuardHook.sol";
import {OneSwapNAVForwarder} from "../src/OneSwapNAVForwarder.sol";

contract NAVOneSwapTest is Test {
    uint256 private constant FIXED_NAV_USD_E8 = 125_000_000;

    function test_onePoolOneSwapRecordsExpectedPoolId() public {
        IPoolManager manager = PoolManager(deployCode("PoolManager.sol:PoolManager", abi.encode(address(this))));
        OneSwapNAVForwarder forwarder = _deployForwarder(manager);
        NAVGuardHook recorder = forwarder.recorder();
        PoolModifyLiquidityTest liquidityRouter = new PoolModifyLiquidityTest(manager);
        PoolSwapTest swapRouter = new PoolSwapTest(manager);
        MockERC20 token0 = new MockERC20("Fixture A", "A", 18);
        MockERC20 token1 = new MockERC20("Fixture B", "B", 18);
        if (address(token0) > address(token1)) (token0, token1) = (token1, token0);
        token0.mint(address(this), 10 ether);
        token1.mint(address(this), 10 ether);
        token0.approve(address(liquidityRouter), 10 ether);
        token1.approve(address(liquidityRouter), 10 ether);
        token0.approve(address(swapRouter), 1 ether);

        PoolKey memory key = PoolKey({
            currency0: Currency.wrap(address(token0)),
            currency1: Currency.wrap(address(token1)),
            fee: 3_000,
            tickSpacing: 60,
            hooks: IHooks(address(forwarder))
        });
        // Hash the fixture fields independently of the forwarder's PoolKey.toId().
        bytes32 expected =
            keccak256(abi.encode(address(token0), address(token1), uint24(3_000), int24(60), address(forwarder)));
        vm.recordLogs();
        manager.initialize(key, uint160(1 << 96));
        recorder.registerPool(expected, keccak256("local pool config"));
        recorder.updatePFTLState(expected, keccak256("local PFTL state"));
        liquidityRouter.modifyLiquidity(key, IPoolManager.ModifyLiquidityParams(-120, 120, 100 ether, 0), "");
        uint256 beforeCount = recorder.poolState(expected).swap_count;

        BalanceDelta result = swapRouter.swap(
            key,
            IPoolManager.SwapParams(true, -0.1 ether, TickMath.MIN_SQRT_PRICE + 1),
            PoolSwapTest.TestSettings(false, false),
            ""
        );
        _assertManagerEvents(address(manager), expected);
        uint256 afterCount = recorder.poolState(expected).swap_count;
        assertEq(beforeCount, 0, "initial observation count");
        assertEq(afterCount - beforeCount, 1, "swap observation delta");
        NAVGuardHook.SwapObservation memory observation = recorder.latestSwapObservation(expected);
        assertEq(observation.pool_id, expected, "recorded PoolId");
        assertEq(observation.sequence, 1, "record sequence");
        assertNotEq(observation.observation_hash, bytes32(0), "persisted record hash");
        assertEq(observation.price_usd_e8, FIXED_NAV_USD_E8, "fixed NAV");
        assertTrue(observation.zero_for_one, "swap direction");
        assertLt(result.amount0(), 0, "token0 spent");
        assertGt(result.amount1(), 0, "token1 received");
        assertEq(observation.amount0_delta, result.amount0(), "token0 delta");
        assertEq(observation.amount1_delta, result.amount1(), "token1 delta");
        assertEq(observation.volume_usd_e8, 12_500_000, "NAV-priced token0 volume");
        assertEq(observation.fee_bps, 30, "static fee");
        assertEq(observation.liquidity, 100 ether, "active pool liquidity");

        emit log_named_bytes32("Expected PoolId", expected);
        emit log_named_bytes32("Recorded PoolId", observation.pool_id);
        emit log_named_bytes32("Observation hash", observation.observation_hash);
        emit log_named_uint("Observation count before", beforeCount);
        emit log_named_uint("Observation count after", afterCount);
        emit log_named_uint("Observation count delta", afterCount - beforeCount);
        emit log_named_uint("Fixed NAV (USD e8)", observation.price_usd_e8);
    }

    function _assertManagerEvents(address manager, bytes32 expected) private {
        Vm.Log[] memory logs = vm.getRecordedLogs();
        uint256 initializes;
        uint256 swaps;
        for (uint256 i; i < logs.length; ++i) {
            if (logs[i].emitter != manager || logs[i].topics.length == 0) continue;
            if (logs[i].topics[0] == IPoolManager.Initialize.selector) {
                assertEq(logs[i].topics[1], expected, "initialized PoolId");
                ++initializes;
            } else if (logs[i].topics[0] == IPoolManager.Swap.selector) {
                assertEq(logs[i].topics[1], expected, "swapped PoolId");
                ++swaps;
            }
        }
        assertEq(initializes, 1, "PoolManager initialize events");
        assertEq(swaps, 1, "PoolManager swap events");
        emit log_named_uint("PoolManager initialize events", initializes);
        emit log_named_uint("PoolManager swap events", swaps);
    }

    function _deployForwarder(IPoolManager manager) private returns (OneSwapNAVForwarder) {
        bytes32 initHash =
            keccak256(abi.encodePacked(type(OneSwapNAVForwarder).creationCode, abi.encode(manager, FIXED_NAV_USD_E8)));
        // v4 reads hook permissions from the low bits of the CREATE2 address.
        for (uint256 i; i < 100_000; ++i) {
            bytes32 salt = bytes32(i);
            address predicted = vm.computeCreate2Address(salt, initHash, address(this));
            if (uint160(predicted) & Hooks.ALL_HOOK_MASK == Hooks.AFTER_SWAP_FLAG) {
                return new OneSwapNAVForwarder{salt: salt}(manager, FIXED_NAV_USD_E8);
            }
        }
        revert("no afterSwap-only address found");
    }
}
