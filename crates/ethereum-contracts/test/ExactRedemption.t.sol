// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {ERC20BridgeVaultL1} from "../src/ERC20BridgeVaultL1.sol";
import {L1MockToken, L1FixedFinality} from "./ERC20BridgeVaultL1.t.sol";

contract ExactRedemptionTest {
    function testRedemptionClearsLastObligation() public {
        uint256 amount = 400_000;
        address recipient = address(0xBEEF);
        L1MockToken token = new L1MockToken();
        L1FixedFinality finality = new L1FixedFinality(recipient, amount);
        ERC20BridgeVaultL1 vault = new ERC20BridgeVaultL1(token, finality, address(token).codehash, address(this));

        token.mint(address(this), amount);
        token.approve(address(vault), amount);
        vault.depositV2(
            amount, "pf1lanecrecipient", bytes32(uint256(1)), keccak256("ethereum-sepolia-usdc-v1-route-binding")
        );
        require(token.balanceOf(address(vault)) == amount, "deposit balance mismatch");
        require(vault.totalObligations() == amount, "deposit obligation mismatch");

        vault.withdrawWithProof(bytes(""), bytes(""));

        require(token.balanceOf(recipient) == amount, "recipient not paid in full");
        require(token.balanceOf(address(vault)) == 0, "vault not empty");
        require(vault.totalObligations() == 0, "obligation not cleared");
        require(vault.consumedWithdrawalIdCommitment(keccak256("l1-withdrawal")), "withdrawal not consumed");
        require(vault.consumedBurnTxIdCommitment(keccak256("l1-burn")), "burn not consumed");
    }
}
