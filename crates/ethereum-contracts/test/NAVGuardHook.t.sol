// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {NAVGuardHook} from "../src/NAVGuardHook.sol";

import {PolicyRegistry} from "../src/PolicyRegistry.sol";

interface HookVm {
    function warp(uint256 timestamp) external;
    function expectRevert(bytes calldata reason) external;
}

contract NAVGuardHookTest {
    HookVm private constant vm = HookVm(address(uint160(uint256(keccak256("hevm cheat code")))));

    MockPoolManager private manager;
    NAVGuardHook private hook;

    bytes32 private constant POOL_ID = bytes32(uint256(0xabc));
    bytes32 private constant POOL_CONFIG_HASH = bytes32(uint256(0x1234));
    bytes32 private constant PFTL_STATE_HASH = bytes32(uint256(0x5678));

    function setUp() public {
        manager = new MockPoolManager();
        hook = new NAVGuardHook(address(manager), address(this), 4, 4, 1, 300);
        manager.setHook(hook);

        hook.registerPool(POOL_ID, POOL_CONFIG_HASH);
        vm.warp(1_000);
        hook.updatePFTLState(POOL_ID, PFTL_STATE_HASH);
    }

    function testSwapProducesObservation() public {
        bytes4 before_selector = manager.beforeSwap(POOL_ID);
        _assertEqBytes4(before_selector, NAVGuardHook.beforeSwap.selector, "before selector");

        bytes4 after_selector = manager.afterSwap(
            NAVGuardHook.SwapObservationInput({
                pool_id: POOL_ID,
                price_usd_e8: 475_000_000,
                zero_for_one: true,
                volume_usd_e8: 10_000e8,
                fee_bps: 30,
                liquidity: 1_000_000,
                amount0_delta: -100,
                amount1_delta: 475
            })
        );
        _assertEqBytes4(after_selector, NAVGuardHook.afterSwap.selector, "after selector");

        NAVGuardHook.PoolState memory state = hook.poolState(POOL_ID);
        _assertEqUint(state.swap_count, 1, "swap count");
        _assertEqUint(state.depth_count, 0, "depth count");
        _assertEqUint(state.checkpoint_count, 1, "checkpoint count");
        _assertTrue(state.swap_root != bytes32(0), "swap root");

        NAVGuardHook.SwapObservation memory observation = hook.latestSwapObservation(POOL_ID);
        _assertEqUint64(observation.sequence, 1, "sequence");
        _assertEqBytes32(observation.pool_id, POOL_ID, "pool id");
        _assertEqUint(observation.price_usd_e8, 475_000_000, "price");
        _assertTrue(observation.zero_for_one, "direction");
        _assertEqUint(observation.volume_usd_e8, 10_000e8, "volume");
        _assertEqUint32(observation.fee_bps, 30, "fee");
        _assertEqUint128(observation.liquidity, 1_000_000, "liquidity");
        _assertEqInt(observation.amount0_delta, -100, "amount0");
        _assertEqInt(observation.amount1_delta, 475, "amount1");
        _assertEqBytes32(observation.pftl_state_hash, PFTL_STATE_HASH, "pftl state");
        _assertTrue(observation.observation_hash != bytes32(0), "observation hash");
    }

    function testLiquidityChangeProducesDepthCheckpoint() public {
        bytes4 add_selector = manager.afterAddLiquidity(
            NAVGuardHook.DepthObservationInput({
                pool_id: POOL_ID, liquidity_delta: 1_000, liquidity_after: 101_000, depth_usd_e8: 500_000e8
            })
        );
        _assertEqBytes4(add_selector, NAVGuardHook.afterAddLiquidity.selector, "add selector");

        NAVGuardHook.PoolState memory state = hook.poolState(POOL_ID);
        _assertEqUint(state.swap_count, 0, "swap count");
        _assertEqUint(state.depth_count, 1, "depth count");
        _assertEqUint(state.checkpoint_count, 1, "checkpoint count");
        _assertTrue(state.depth_root != bytes32(0), "depth root");

        NAVGuardHook.DepthObservation memory observation = hook.latestDepthObservation(POOL_ID);
        _assertEqUint64(observation.sequence, 1, "sequence");
        _assertEqBytes32(observation.pool_id, POOL_ID, "pool id");
        _assertTrue(observation.added, "added");
        _assertEqUint128(observation.liquidity_delta, 1_000, "delta");
        _assertEqUint128(observation.liquidity_after, 101_000, "liquidity after");
        _assertEqUint(observation.depth_usd_e8, 500_000e8, "depth");
        _assertEqBytes32(observation.pftl_state_hash, PFTL_STATE_HASH, "pftl state");
        _assertTrue(observation.observation_hash != bytes32(0), "observation hash");

        bytes4 remove_selector = manager.afterRemoveLiquidity(
            NAVGuardHook.DepthObservationInput({
                pool_id: POOL_ID, liquidity_delta: 250, liquidity_after: 100_750, depth_usd_e8: 498_000e8
            })
        );
        _assertEqBytes4(remove_selector, NAVGuardHook.afterRemoveLiquidity.selector, "remove selector");
        observation = hook.latestDepthObservation(POOL_ID);
        _assertTrue(!observation.added, "removed");
        _assertEqUint64(observation.sequence, 2, "remove sequence");
    }

    function testSwapGateIncludesLastFreshSecond() public {
        vm.warp(1_300);
        _assertTrue(hook.isPFTLStateFresh(POOL_ID), "fresh at limit");
        _assertEqBytes4(manager.beforeSwap(POOL_ID), NAVGuardHook.beforeSwap.selector, "swap at limit");

        vm.warp(1_301);
        _assertTrue(!hook.isPFTLStateFresh(POOL_ID), "stale past limit");
        _expectBeforeSwapRevert(POOL_ID);

        hook.updatePFTLState(POOL_ID, PFTL_STATE_HASH);
        _assertTrue(hook.isPFTLStateFresh(POOL_ID), "fresh after update");
        _assertEqBytes4(manager.beforeSwap(POOL_ID), NAVGuardHook.beforeSwap.selector, "swap after update");
    }

    function testManualCheckpointPreservesAutomaticCadence() public {
        hook = new NAVGuardHook(address(manager), address(this), 4, 4, 3, 300);
        manager.setHook(hook);
        vm.warp(1_000);
        hook.registerPool(POOL_ID, POOL_CONFIG_HASH);
        hook.updatePFTLState(POOL_ID, PFTL_STATE_HASH);

        _assertEqUint(_countdown(bytes32(uint256(0xdef))), 0, "unknown pool");
        _assertEqUint(_countdown(POOL_ID), 3, "initial interval");

        NAVGuardHook.SwapObservationInput memory swap = NAVGuardHook.SwapObservationInput({
            pool_id: POOL_ID,
            price_usd_e8: 475_000_000,
            zero_for_one: true,
            volume_usd_e8: 10_000e8,
            fee_bps: 30,
            liquidity: 1_000_000,
            amount0_delta: -100,
            amount1_delta: 475
        });
        manager.afterSwap(swap);
        _assertEqUint(_countdown(POOL_ID), 2, "after swap");

        hook.checkpoint(POOL_ID);
        _assertEqUint(hook.poolState(POOL_ID).checkpoint_count, 1, "manual checkpoint");
        _assertEqUint(_countdown(POOL_ID), 2, "after manual checkpoint");

        manager.afterAddLiquidity(
            NAVGuardHook.DepthObservationInput({
                pool_id: POOL_ID, liquidity_delta: 1_000, liquidity_after: 101_000, depth_usd_e8: 500_000e8
            })
        );
        _assertEqUint(_countdown(POOL_ID), 1, "after liquidity");

        manager.afterSwap(swap);
        _assertEqUint(_countdown(POOL_ID), 3, "next interval");
        _assertEqUint(hook.poolState(POOL_ID).checkpoint_count, 2, "automatic checkpoint");
    }

    function _countdown(bytes32 pool_id) private view returns (uint256) {
        (bool success, bytes memory data) =
            address(hook).staticcall(abi.encodeWithSignature("observationsUntilCheckpoint(bytes32)", pool_id));
        _assertTrue(success, "countdown call failed");
        _assertEqUint(data.length, 32, "countdown return length");
        return abi.decode(data, (uint256));
    }

    function testVenueFreshnessAndCheckpointIsolation() public {
        PolicyRegistry registry = new PolicyRegistry(address(this));
        bytes32 policy = registry.registerPolicy(
            keccak256("program"),
            keccak256("policy"),
            keccak256("params"),
            POOL_ID,
            POOL_CONFIG_HASH,
            address(hook).codehash,
            10,
            0
        );
        bytes32 venue = registry.eligibleVenuePage(0, 1)[0];
        _assertEqBytes32(venue, POOL_ID, "registered venue");
        PolicyRegistry.Policy memory binding = registry.getPolicy(policy);
        _assertEqBytes32(binding.venue_id, venue, "policy venue");
        _assertEqBytes32(binding.pool_config_hash, hook.poolState(venue).pool_config_hash, "pool config");
        _assertEqBytes32(binding.hook_code_hash, address(hook).codehash, "hook code");

        vm.warp(1_300);
        _assertTrue(registry.isPolicyActive(policy, 10), "active at epoch 10");
        _assertSwapProgress(venue, 0);
        NAVGuardHook.SwapObservationInput memory swap =
            NAVGuardHook.SwapObservationInput(venue, 475_000_000, true, 10_000e8, 30, 1_000_000, -100, 475);
        _assertEqBytes4(manager.beforeSwap(venue), NAVGuardHook.beforeSwap.selector, "fresh before swap");
        _assertEqBytes4(manager.afterSwap(swap), NAVGuardHook.afterSwap.selector, "fresh after swap");
        _assertSwapProgress(venue, 1);

        vm.warp(1_301);
        _assertTrue(registry.isPolicyActive(policy, 10), "stale hook does not deactivate policy");
        bytes memory stale = abi.encodeWithSelector(NAVGuardHook.StalePFTLState.selector, venue, 1_301, 1_300);
        vm.expectRevert(stale);
        manager.beforeSwap(venue);
        vm.expectRevert(stale);
        manager.afterSwap(swap);
        _assertSwapProgress(venue, 1);

        registry.deactivatePolicy(policy, 11);
        hook.updatePFTLState(venue, PFTL_STATE_HASH);
        _assertEqBytes32(registry.eligibleVenuePage(0, 1)[0], venue, "venue still discoverable");
        _assertTrue(!registry.isPolicyActive(policy, 11), "refresh does not reactivate policy");
        _assertEqBytes4(manager.beforeSwap(venue), NAVGuardHook.beforeSwap.selector, "fresh despite inactive policy");
        _assertSwapProgress(venue, 1);
    }

    function _assertSwapProgress(bytes32 venue, uint256 expected) private view {
        NAVGuardHook.PoolState memory state = hook.poolState(venue);
        _assertEqUint(state.swap_count, expected, "swap count");
        _assertEqUint(state.checkpoint_count, expected, "interval-one checkpoints");
        _assertEqUint(hook.observationsUntilCheckpoint(venue), 1, "checkpoint countdown");
    }

    function testStaleStateRejectionWorks() public {
        vm.warp(1_301);
        _assertTrue(!hook.isPFTLStateFresh(POOL_ID), "stale state");

        _expectBeforeSwapRevert(POOL_ID);
        _expectAfterSwapRevert(
            NAVGuardHook.SwapObservationInput({
                pool_id: POOL_ID,
                price_usd_e8: 475_000_000,
                zero_for_one: true,
                volume_usd_e8: 10_000e8,
                fee_bps: 30,
                liquidity: 1_000_000,
                amount0_delta: -100,
                amount1_delta: 475
            })
        );
    }

    function _expectBeforeSwapRevert(bytes32 pool_id) private view {
        try manager.beforeSwap(pool_id) returns (bytes4) {
            revert("expected beforeSwap revert");
        } catch {}
    }

    function _expectAfterSwapRevert(NAVGuardHook.SwapObservationInput memory input) private {
        try manager.afterSwap(input) returns (bytes4) {
            revert("expected afterSwap revert");
        } catch {}
    }

    function _assertTrue(bool value, string memory message) private pure {
        if (!value) {
            revert(message);
        }
    }

    function _assertEqBytes4(bytes4 actual, bytes4 expected, string memory message) private pure {
        if (actual != expected) {
            revert(message);
        }
    }

    function _assertEqBytes32(bytes32 actual, bytes32 expected, string memory message) private pure {
        if (actual != expected) {
            revert(message);
        }
    }

    function _assertEqUint64(uint64 actual, uint64 expected, string memory message) private pure {
        if (actual != expected) {
            revert(message);
        }
    }

    function _assertEqUint32(uint32 actual, uint32 expected, string memory message) private pure {
        if (actual != expected) {
            revert(message);
        }
    }

    function _assertEqUint128(uint128 actual, uint128 expected, string memory message) private pure {
        if (actual != expected) {
            revert(message);
        }
    }

    function _assertEqUint(uint256 actual, uint256 expected, string memory message) private pure {
        if (actual != expected) {
            revert(message);
        }
    }

    function _assertEqInt(int256 actual, int256 expected, string memory message) private pure {
        if (actual != expected) {
            revert(message);
        }
    }
}

contract MockPoolManager {
    NAVGuardHook private hook;

    function setHook(NAVGuardHook hook_) external {
        hook = hook_;
    }

    function beforeSwap(bytes32 pool_id) external view returns (bytes4) {
        return hook.beforeSwap(pool_id);
    }

    function afterSwap(NAVGuardHook.SwapObservationInput memory input) external returns (bytes4) {
        return hook.afterSwap(input);
    }

    function afterAddLiquidity(NAVGuardHook.DepthObservationInput memory input) external returns (bytes4) {
        return hook.afterAddLiquidity(input);
    }

    function afterRemoveLiquidity(NAVGuardHook.DepthObservationInput memory input) external returns (bytes4) {
        return hook.afterRemoveLiquidity(input);
    }
}
