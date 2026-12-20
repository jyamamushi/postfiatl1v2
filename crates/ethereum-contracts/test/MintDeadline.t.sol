// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {PFTLUniswapPrimaryMarketV2} from "../src/PFTLUniswapPrimaryMarketV2.sol";
import {MockA666Token, MockReceiptFinalityVerifier, VmV2} from "./PFTLUniswapPrimaryMarketV2.t.sol";

contract MintDeadlineTest {
    VmV2 private constant vm = VmV2(address(uint160(uint256(keccak256("hevm cheat code")))));
    address private constant RECIPIENT = address(0xA666);
    uint256 private constant AMOUNT = 250_000e6;

    MockA666Token private token;
    MockReceiptFinalityVerifier private verifier;
    PFTLUniswapPrimaryMarketV2 private controller;

    function setUp() public {
        token = new MockA666Token();
        verifier = new MockReceiptFinalityVerifier();
        controller = new PFTLUniswapPrimaryMarketV2(
            token,
            verifier,
            PFTLUniswapPrimaryMarketV2.Config({
                destinationChainId: block.chainid,
                settlementAssetId: _id(3),
                nativeNavAssetId: _id(5),
                uniswapPoolId: bytes32(uint256(10)),
                routeSupplyCapAtoms: 2_000_000e6,
                packetNotionalCapAtoms: AMOUNT,
                governance: address(this)
            })
        );
        controller.setMintPaused(false);
    }

    function testMintIncludesDeadlineSecond() public {
        PFTLUniswapPrimaryMarketV2.MintPacket memory onTime = _packet(11);
        PFTLUniswapPrimaryMarketV2.MintPacket memory late = _packet(12);
        bytes32 onTimeDigest = controller.packetDigest(onTime);
        bytes32 lateDigest = controller.packetDigest(late);
        verifier.setAccepted(onTimeDigest, true);
        verifier.setAccepted(lateDigest, true);

        vm.warp(500);
        require(controller.consumeMintOnly(onTime) == onTimeDigest, "wrong digest");
        require(controller.consumedPacket(onTimeDigest), "deadline mint not consumed");
        _assertSingleMint();

        vm.warp(501);
        vm.expectRevert(abi.encodeWithSelector(PFTLUniswapPrimaryMarketV2.DeadlineExpired.selector, 501, 500));
        controller.consumeMintOnly(late);
        require(!controller.consumedPacket(lateDigest), "expired packet consumed");
        _assertSingleMint();
    }

    function _assertSingleMint() private view {
        require(controller.outstandingMintedAtoms() == AMOUNT, "outstanding mint");
        require(token.balanceOf(RECIPIENT) == AMOUNT, "recipient balance");
    }

    function _id(uint256 value) private pure returns (bytes memory) {
        return bytes.concat(bytes32(value), bytes16(uint128(value + 1)));
    }

    function _packet(uint256 nonce) private view returns (PFTLUniswapPrimaryMarketV2.MintPacket memory) {
        return PFTLUniswapPrimaryMarketV2.MintPacket({
            routeConfigDigest: _id(1),
            sourcePacketHash: _id(nonce + 2),
            reservationId: _id(19),
            sourceReceiptHash: _id(nonce + 4),
            sourceReceiptRoot: _id(17),
            settlementAssetId: _id(3),
            nativeNavAssetId: _id(5),
            pricingReservePacketHash: _id(7),
            policyHashCommitment: bytes32(uint256(9)),
            routeEpoch: 1,
            pricingNavEpoch: 12,
            deadline: 500,
            nonce: bytes32(nonce),
            destinationChainId: block.chainid,
            destinationController: address(controller),
            wrappedToken: address(token),
            ethereumRecipient: RECIPIENT,
            mintAmountAtoms: AMOUNT,
            settlementValueAtoms: 251_250e6
        });
    }
}
