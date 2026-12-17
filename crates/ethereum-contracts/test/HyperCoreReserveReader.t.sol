// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {HyperCoreReserveReader} from "../src/HyperCoreReserveReader.sol";

interface MarkPriceVm {
    function mockCall(address callee, bytes calldata data, bytes calldata returnData) external;
}

contract SpotPriceHarness is HyperCoreReserveReader {
    function spotPriceUsdE8(SpotRequest calldata spot) external view returns (uint64) {
        return _spotPriceUsdE8(spot);
    }
}

contract HyperCoreReserveReaderTest {
    HyperCoreReserveReader internal reader;

    function setUp() public {
        reader = new HyperCoreReserveReader();
    }

    function testSpotMarkScalingByAssetDecimals() public {
        MarkPriceVm vm = MarkPriceVm(address(uint160(uint256(keccak256("hevm cheat code")))));
        vm.mockCall(address(0x806), abi.encode(uint32(159)), abi.encode(uint64(123)));
        vm.mockCall(address(0x806), abi.encode(uint32(224)), abi.encode(uint64(456)));

        SpotPriceHarness harness = new SpotPriceHarness();
        uint64 hype = harness.spotPriceUsdE8(HyperCoreReserveReader.SpotRequest(150, 8, 159, 2));
        uint64 xmr1 = harness.spotPriceUsdE8(HyperCoreReserveReader.SpotRequest(404, 8, 224, 3));
        require(hype != 123_000 && xmr1 != 4_560_000, "tenfold spot mark undercount");
        require(hype == 1_230_000, "wrong HYPE price in USD E8");
        require(xmr1 == 45_600_000, "wrong XMR1 price in USD E8");
    }

    function testRejectsZeroAccountBeforeReadingPrecompiles() public {
        uint32[] memory perps = new uint32[](0);
        HyperCoreReserveReader.SpotRequest[] memory spots = new HyperCoreReserveReader.SpotRequest[](0);
        (bool ok,) =
            address(reader).call(abi.encodeCall(reader.snapshot, (address(0), perps, spots, bytes32(uint256(1)))));
        require(!ok, "zero account accepted");
    }

    function testRejectsDuplicateOrUnsortedPerpSetBeforeReadingPrecompiles() public {
        uint32[] memory perps = new uint32[](2);
        perps[0] = 7;
        perps[1] = 7;
        HyperCoreReserveReader.SpotRequest[] memory spots = new HyperCoreReserveReader.SpotRequest[](0);
        (bool ok,) =
            address(reader).call(abi.encodeCall(reader.snapshot, (address(1), perps, spots, bytes32(uint256(1)))));
        require(!ok, "duplicate perp accepted");
    }

    function testRejectsDuplicateOrUnsortedSpotSetBeforeReadingPrecompiles() public {
        uint32[] memory perps = new uint32[](0);
        HyperCoreReserveReader.SpotRequest[] memory spots = new HyperCoreReserveReader.SpotRequest[](2);
        spots[0] =
            HyperCoreReserveReader.SpotRequest({token: 404, weiDecimals: 8, priceAsset: 224, priceAssetSzDecimals: 3});
        spots[1] = spots[0];
        (bool ok,) =
            address(reader).call(abi.encodeCall(reader.snapshot, (address(1), perps, spots, bytes32(uint256(1)))));
        require(!ok, "duplicate spot accepted");
    }
}
