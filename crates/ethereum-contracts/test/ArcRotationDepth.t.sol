// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {ArcEraTest} from "./PfUsdcArcIngressVerifier.t.sol";
import {PfUsdcArcIngressVerifier} from "../src/PfUsdcArcIngressVerifier.sol";

contract ArcRotationDepthTest is ArcEraTest {
    /// @dev The inherited proof stub isolates era and replay checks.
    /// forge-config: default.fuzz.runs = 256
    function testFuzzRotationDepthAndRetry(uint32 seed) public {
        uint64 start = uint64(seed) + 11;
        pin = new PfUsdcArcIngressVerifier(this, bytes32(uint256(1)), keccak256(new bytes(80)), 10, bytes32(uint256(1)));
        pin.admit(journal(100, start, 1, 1, start), hex"01");
        checkState(start, 1, false, false);

        for (uint64 i = 1; i <= 64; ++i) {
            pin.admit(journal(i, start + i, i, i + 1, start + i), hex"01");
        }
        checkState(start + 64, 65, false, false);
        pin.admit(journal(101, start, 1, 1, start), hex"01");
        checkState(start + 64, 65, true, false);

        // The original pin is still inside the age window, but now 65 rotations behind.
        uint64 latest = start + 65;
        pin.admit(journal(65, latest, 65, 66, latest), hex"01");
        checkState(latest, 66, true, false);
        expectError(journal(102, start, 1, 1, start), PfUsdcArcIngressVerifier.InvalidEra.selector);
        checkState(latest, 66, true, false);

        bytes memory retry = journal(102, latest, 65, 66, latest);
        pin.admit(retry, hex"01");
        checkState(latest, 66, true, true);
        expectError(retry, PfUsdcArcIngressVerifier.InvalidProof.selector);
        checkState(latest, 66, true, true);
    }

    function checkState(uint64 height, uint256 set, bool oldConsumed, bool retryConsumed) internal view {
        require(pin.head() == height, "head");
        require(pin.validators() == bytes32(set), "validators");
        require(pin.consumed(bytes32(uint256(100))), "original ID");
        require(pin.consumed(bytes32(uint256(101))) == oldConsumed, "depth 64 ID");
        require(pin.consumed(bytes32(uint256(102))) == retryConsumed, "retry ID");
    }

    function expectError(bytes memory data, bytes4 expected) internal {
        try pin.admit(data, hex"01") {
            revert("unexpected admission");
        } catch (bytes memory reason) {
            require(reason.length == 4 && bytes4(reason) == expected, "wrong error");
        }
    }
}
