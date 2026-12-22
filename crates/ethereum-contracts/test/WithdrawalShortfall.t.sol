// SPDX-License-Identifier: MIT OR Apache-2.0
pragma solidity ^0.8.24;

import {ERC20BridgeVault, IERC20BridgeToken} from "../src/ERC20BridgeVault.sol";
import {BridgeVaultVm, MockERC20, MockWithdrawalVerifier} from "./ERC20BridgeVault.t.sol";

contract WithdrawalShortfallTest {
    BridgeVaultVm private constant vm = BridgeVaultVm(address(uint160(uint256(keccak256("hevm cheat code")))));
    address private constant RECIPIENT = address(0xBEEF);
    uint64 private constant PFTL_CHAIN_ID = 65_100;
    bytes private constant PFTL_WITHDRAWAL_HASH =
        hex"0102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f30";

    MockERC20 private token;
    MockWithdrawalVerifier private verifier;
    ERC20BridgeVault private vault;

    function setUp() public {
        token = new MockERC20();
        verifier = new MockWithdrawalVerifier();
        vault = new ERC20BridgeVault(
            IERC20BridgeToken(address(token)), verifier, address(this), PFTL_CHAIN_ID, _assetId(), 100, 1_000
        );
    }

    function testShortfallTracksPartialFundingAndClaim() public {
        vm.warp(1_000);
        require(_shortfall(bytes32(0)) == 0, "unknown withdrawal");
        ERC20BridgeVault.WithdrawalPacket memory packet = _packet(1_500_000, RECIPIENT, bytes32(uint256(0x101)));
        verifier.approve(vault.withdrawalPacketDigest(packet), keccak256(PFTL_WITHDRAWAL_HASH));
        bytes32 pending_id = vault.submitWithdrawal(packet, PFTL_WITHDRAWAL_HASH);
        require(_shortfall(pending_id) == 0, "pending withdrawal");

        vm.warp(1_100);
        vault.finalizeWithdrawal(pending_id);
        require(_shortfall(pending_id) == 1_500_000, "unfunded withdrawal");
        token.mint(address(vault), 1_000_000);
        require(_shortfall(pending_id) == 500_000, "partial funding");
        try vault.claimWithdrawal(pending_id) {
            revert("underfunded claim succeeded");
        } catch (bytes memory reason) {
            require(bytes4(reason) == ERC20BridgeVault.InsufficientVaultLiquidity.selector, "wrong claim error");
        }
        require(_shortfall(pending_id) == 500_000, "failed claim changed shortfall");

        token.mint(address(vault), 500_001);
        require(_shortfall(pending_id) == 0, "surplus funding");
        vault.claimWithdrawal(pending_id);
        require(_shortfall(pending_id) == 0, "claimed withdrawal");
        require(token.balanceOf(RECIPIENT) == 1_500_000, "recipient balance");
        require(token.balanceOf(address(vault)) == 1, "vault balance");
    }

    function _shortfall(bytes32 pending_id) private view returns (uint256) {
        (bool ok, bytes memory result) =
            address(vault).staticcall(abi.encodeWithSignature("withdrawalLiquidityShortfall(bytes32)", pending_id));
        require(ok && result.length == 32, "missing or invalid shortfall getter");
        return abi.decode(result, (uint256));
    }

    function _packet(uint256 amount, address recipient, bytes32 burn_seed)
        private
        view
        returns (ERC20BridgeVault.WithdrawalPacket memory packet)
    {
        packet.pftl_chain_id = PFTL_CHAIN_ID;
        packet.source_chain_id = block.chainid;
        packet.vault_address = address(vault);
        packet.token_address = address(token);
        packet.vault_bridge_asset_id = _assetId();
        packet.burn_tx_id = _pftlHash(burn_seed);
        packet.withdrawal_id = _pftlHash(keccak256(abi.encode("withdrawal", burn_seed)));
        packet.recipient = recipient;
        packet.amount = amount;
        packet.source_bucket_id = _pftlHash(bytes32(uint256(0xbbbb)));
        packet.destination_hash = _pftlHash(keccak256(abi.encode(recipient)));
        packet.finalized_height = 77;
        packet.evidence_root = _pftlHash(bytes32(uint256(0xeeee)));
    }

    function _assetId() private pure returns (bytes memory) {
        return _pftlHash(bytes32(uint256(0xaaaa)));
    }

    function _pftlHash(bytes32 seed) private pure returns (bytes memory) {
        return abi.encodePacked(keccak256(abi.encode("left", seed)), bytes16(keccak256(abi.encode("right", seed))));
    }
}
