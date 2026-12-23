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

    function _fillRoute() private returns (bytes32[8] memory digests) {
        for (uint128 i = 1; i <= 8; ++i) {
            (PFTLUniswapPrimaryMarketV2.MintPacket memory packet, bytes32 digest) = _acceptedPacket(i, 500);
            digests[i - 1] = digest;
            controller.consumeMintOnly(packet);
            require(controller.consumedPacket(digest), "successful mint must consume digest");
        }
        _assertSupply(2_000_000e6);
    }

    function testEighthMintFillsRouteCap() public {
        _fillRoute();
        (PFTLUniswapPrimaryMarketV2.MintPacket memory ninth, bytes32 ninthDigest) = _acceptedPacket(9, 500);
        vm.expectRevert(
            abi.encodeWithSelector(PFTLUniswapPrimaryMarketV2.RouteSupplyCapExceeded.selector, 2_250_000e6, 2_000_000e6)
        );
        controller.consumeMintOnly(ninth);
        require(!controller.consumedPacket(ninthDigest), "rejected mint consumed digest");
        _assertSupply(2_000_000e6);
    }

    /// forge-config: default.fuzz.runs = 256
    function testFuzzTwoBurnsReopenCapacityAtDeadline(uint64 seed) public {
        bytes32[8] memory prior = _fillRoute();
        (PFTLUniswapPrimaryMarketV2.MintPacket memory ninth, bytes32 digest) = _acceptedPacket(9, 500);
        uint256 first = 1 + uint256(seed) % (250_000e6 - 1);
        _burn(first, 1);
        _assertAccounting(2_000_000e6, first);

        vm.expectRevert(
            abi.encodeWithSelector(
                PFTLUniswapPrimaryMarketV2.RouteSupplyCapExceeded.selector, 2_250_000e6 - first, 2_000_000e6
            )
        );
        controller.consumeMintOnly(ninth);
        require(!controller.consumedPacket(digest), "partial burn consumed ninth");
        _assertAccounting(2_000_000e6, first);

        _burn(250_000e6 - first, 2);
        _assertAccounting(2_000_000e6, 250_000e6);
        vm.warp(500);
        require(controller.consumeMintOnly(ninth) == digest, "wrong ninth digest");
        require(controller.consumedPacket(digest), "ninth not consumed");
        _assertAccounting(2_250_000e6, 250_000e6);

        _rejectExpiredPacket(10);
        _assertAccounting(2_250_000e6, 250_000e6);
        require(controller.consumedPacket(digest), "lost ninth consumption");
        for (uint256 i; i < prior.length; ++i) {
            require(controller.consumedPacket(prior[i]), "lost prior consumption");
        }
    }

    function _burn(uint256 amount, uint256 nonce) private {
        vm.prank(RECIPIENT);
        controller.burnForPftlReturn(amount, "pftl-recipient", _id(5, 6), bytes32(nonce));
        require(controller.consumedReturnNonce(bytes32(nonce)), "unused return nonce");
    }

    function _assertAccounting(uint256 minted, uint256 burned) private view {
        require(controller.totalMintedAtoms() == minted, "lifetime minted");
        require(controller.totalReturnBurnedAtoms() == burned, "lifetime burned");
        _assertSupply(minted - burned);
    }

    function testMintIncludesDeadlineSecond() public {
        (PFTLUniswapPrimaryMarketV2.MintPacket memory onTime, bytes32 onTimeDigest) = _acceptedPacket(11, 500);
        vm.warp(500);
        require(controller.consumeMintOnly(onTime) == onTimeDigest, "wrong digest");
        require(controller.consumedPacket(onTimeDigest), "deadline mint not consumed");
        _assertSupply(250_000e6);
        _rejectExpiredPacket(12);
        _assertSupply(250_000e6);
    }

    function _rejectExpiredPacket(uint128 index) private {
        (PFTLUniswapPrimaryMarketV2.MintPacket memory late, bytes32 lateDigest) = _acceptedPacket(index, 500);
        vm.warp(501);
        vm.expectRevert(abi.encodeWithSelector(PFTLUniswapPrimaryMarketV2.DeadlineExpired.selector, 501, 500));
        controller.consumeMintOnly(late);
        require(!controller.consumedPacket(lateDigest), "expired packet consumed");
    }

    function _assertSupply(uint256 expected) private view {
        require(controller.outstandingMintedAtoms() == expected, "outstanding supply");
        require(token.totalSupply() == expected, "token supply");
        require(token.balanceOf(RECIPIENT) == expected, "recipient balance");
    }

    function _id(uint256 prefix, uint128 suffix) private pure returns (bytes memory) {
        return bytes.concat(bytes32(prefix), bytes16(suffix));
    }

    function _acceptedPacket(uint128 index, uint64 deadline)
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
            deadline: deadline,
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
