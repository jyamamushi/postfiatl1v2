// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {WETHBridgeVaultL1} from "../src/WETHBridgeVaultL1.sol";
import {WETHVaultMockToken, WETHVaultFixedFinality} from "./WETHBridgeVaultL1.t.sol";

contract PfethCeilingTest {
    function testLastAtomFillsPfethSupply() public {
        WETHVaultMockToken token = new WETHVaultMockToken();
        WETHVaultFixedFinality finality = new WETHVaultFixedFinality(address(this), 1);
        WETHBridgeVaultL1 vault = new WETHBridgeVaultL1(token, finality, address(token).codehash, address(this));
        uint256 M = uint256(type(uint64).max);
        uint256 funding = (M + 1) * 1e9;
        token.mint(address(this), funding);
        token.approve(address(vault), funding);

        bytes32 binding = keccak256("ethereum-mainnet-weth-v1-route-binding");
        vault.depositV2(M - 1, "pf1pfethholder", bytes32(uint256(1)), binding);
        bytes32 lastId = vault.depositV2(1, "pf1pfethholder", bytes32(uint256(2)), binding);
        require(vault.depositSeen(lastId), "last deposit missing");
        require(vault.totalObligations() == M, "ceiling not reached");
        require(token.balanceOf(address(vault)) == M * 1e9, "incorrect backing at ceiling");

        try vault.depositV2(1, "pf1pfethholder", bytes32(uint256(3)), binding) {
            revert("deposit above ceiling accepted");
        } catch (bytes memory reason) {
            require(
                reason.length == 4 && bytes4(reason) == WETHBridgeVaultL1.TotalObligationsOverflow.selector,
                "wrong error"
            );
        }
        require(vault.totalObligations() == M, "overflow changed obligations");
        require(token.balanceOf(address(vault)) == M * 1e9, "overflow changed backing");
        require(token.balanceOf(address(this)) == 1e9, "depositor lost remaining WETH");
    }
}
