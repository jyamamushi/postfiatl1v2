// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity 0.8.26;

import {IHooks} from "v4-core/src/interfaces/IHooks.sol";
import {IPoolManager} from "v4-core/src/interfaces/IPoolManager.sol";
import {StateLibrary} from "v4-core/src/libraries/StateLibrary.sol";
import {PoolId} from "v4-core/src/types/PoolId.sol";
import {PoolKey} from "v4-core/src/types/PoolKey.sol";
import {BalanceDelta} from "v4-core/src/types/BalanceDelta.sol";
import {NAVGuardHook} from "navguard/NAVGuardHook.sol";

/// @notice Local prototype for a static-fee pool with an 18-decimal token0.
contract OneSwapNAVForwarder {
    IPoolManager public immutable manager;
    NAVGuardHook public immutable recorder;
    uint256 public immutable navUsdE8;

    error NotPoolManager();

    constructor(IPoolManager manager_, uint256 navUsdE8_) {
        manager = manager_;
        navUsdE8 = navUsdE8_;
        recorder = new NAVGuardHook(address(this), msg.sender, 4, 4, 16, 1 hours);
    }

    function afterSwap(
        address,
        PoolKey calldata key,
        IPoolManager.SwapParams calldata params,
        BalanceDelta delta,
        bytes calldata
    ) external returns (bytes4, int128) {
        if (msg.sender != address(manager)) revert NotPoolManager();

        PoolId id = key.toId();
        int256 amount0 = delta.amount0();
        // The signed delta came from int128. Its absolute value fits in uint256.
        uint256 token0Amount = uint256(amount0 < 0 ? -amount0 : amount0);
        recorder.afterSwap(
            NAVGuardHook.SwapObservationInput({
                pool_id: PoolId.unwrap(id),
                price_usd_e8: navUsdE8,
                zero_for_one: params.zeroForOne,
                volume_usd_e8: token0Amount * navUsdE8 / 1e18,
                fee_bps: key.fee / 100,
                liquidity: StateLibrary.getLiquidity(manager, id),
                amount0_delta: amount0,
                amount1_delta: delta.amount1()
            })
        );
        return (IHooks.afterSwap.selector, 0);
    }
}
