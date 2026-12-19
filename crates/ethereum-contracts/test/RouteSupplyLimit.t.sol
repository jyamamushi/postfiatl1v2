// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {PFTLUniswapPrimaryMarketV2} from "../src/PFTLUniswapPrimaryMarketV2.sol";
import {MockA666Token, MockReceiptFinalityVerifier, VmV2} from "./PFTLUniswapPrimaryMarketV2.t.sol";

contract RouteSupplyLimitTest {
    VmV2 private constant vm = VmV2(address(uint160(uint256(keccak256("hevm cheat code")))));
    address private constant RECIPIENT = address(0xA666);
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
                settlementAssetId: _id(3, 4),
                nativeNavAssetId: _id(5, 6),
                uniswapPoolId: bytes32(uint256(10)),
                routeSupplyCapAtoms: 2_000_000e6,
                packetNotionalCapAtoms: 250_000e6,
                governance: address(this)
            })
        );
        controller.setMintPaused(false);
    }

    function testEighthMintFillsRouteCap() public {
        for (uint128 i = 1; i <= 8; ++i) {
            (PFTLUniswapPrimaryMarketV2.MintPacket memory packet, bytes32 digest) = _acceptedPacket(i);
            controller.consumeMintOnly(packet);
            require(controller.consumedPacket(digest), "successful mint must consume digest");
        }
        _assertAtCap();

        (PFTLUniswapPrimaryMarketV2.MintPacket memory ninth, bytes32 ninthDigest) = _acceptedPacket(9);
        vm.expectRevert(
            abi.encodeWithSelector(PFTLUniswapPrimaryMarketV2.RouteSupplyCapExceeded.selector, 2_250_000e6, 2_000_000e6)
        );
        controller.consumeMintOnly(ninth);
        require(!controller.consumedPacket(ninthDigest), "rejected mint consumed digest");
        _assertAtCap();
    }

    function _assertAtCap() private view {
        require(controller.outstandingMintedAtoms() == 2_000_000e6, "outstanding supply");
        require(token.balanceOf(RECIPIENT) == 2_000_000e6, "recipient balance");
    }

    function _id(uint256 prefix, uint128 suffix) private pure returns (bytes memory) {
        return bytes.concat(bytes32(prefix), bytes16(suffix));
    }

    function _acceptedPacket(uint128 index)
        private
        returns (PFTLUniswapPrimaryMarketV2.MintPacket memory packet, bytes32 digest)
    {
        packet = PFTLUniswapPrimaryMarketV2.MintPacket({
            routeConfigDigest: _id(1, 2),
            sourcePacketHash: _id(13, index),
            reservationId: _id(19, index),
            sourceReceiptHash: _id(15, index),
            sourceReceiptRoot: _id(17, 18),
            settlementAssetId: _id(3, 4),
            nativeNavAssetId: _id(5, 6),
            pricingReservePacketHash: _id(7, 8),
            policyHashCommitment: bytes32(uint256(9)),
            routeEpoch: 1,
            pricingNavEpoch: 12,
            deadline: uint64(block.timestamp + 1 hours),
            nonce: bytes32(uint256(index)),
            destinationChainId: block.chainid,
            destinationController: address(controller),
            wrappedToken: address(token),
            ethereumRecipient: RECIPIENT,
            mintAmountAtoms: 250_000e6,
            settlementValueAtoms: 251_250e6
        });
        digest = controller.packetDigest(packet);
        verifier.setAccepted(digest, true);
    }
}
