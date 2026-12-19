// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {ERC20BridgeVaultV2, IArbSysPfUsdcV1} from "../src/ERC20BridgeVaultV2.sol";
import {Tier4MockToken, Tier4TemporaryFinality, Tier4MockIngressAnchor} from "./PFUSDCTier4.t.sol";

contract DirectIngressLimitTest {
    function testDirectIngressAcceptsUint64Maximum() public {
        Tier4MockToken token = new Tier4MockToken();
        ERC20BridgeVaultV2 vault = new ERC20BridgeVaultV2(
            token,
            new Tier4TemporaryFinality(),
            address(token).codehash,
            IArbSysPfUsdcV1(address(0)),
            address(new Tier4MockIngressAnchor()),
            address(this)
        );
        bytes32 route = keccak256("direct ingress");
        uint256 maximum = type(uint64).max;
        // Leave enough balance and allowance for the second deposit to succeed absent the limit.
        token.mint(address(this), 2 * maximum + 1);
        token.approve(address(vault), 2 * maximum + 1);

        bytes32 id = vault.depositV2(maximum, "alice", bytes32(uint256(1)), route);
        require(vault.depositSeen(id), "maximum deposit not recorded");
        require(token.balanceOf(address(vault)) == maximum, "wrong vault balance");
        bytes32 accumulator = vault.depositAccumulator();
        require(accumulator != bytes32(0), "empty accumulator");

        try vault.depositV2(maximum + 1, "alice", bytes32(uint256(2)), route) {
            revert("oversized deposit accepted");
        } catch (bytes memory reason) {
            require(reason.length == 4 && bytes4(reason) == ERC20BridgeVaultV2.InvalidAmount.selector, "wrong error");
        }
        require(vault.depositAccumulator() == accumulator, "accumulator changed");
        require(token.balanceOf(address(vault)) == maximum, "vault balance changed");
        require(token.balanceOf(address(this)) == maximum + 1, "depositor balance changed");
    }
}
