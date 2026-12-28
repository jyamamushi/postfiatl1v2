import test from 'node:test';
import assert from 'node:assert/strict';
import { pfusdcWithdrawalCapacity, preparePfusdcWithdrawal, recoverablePfusdcWithdrawal } from './pfusdc-withdrawal.js';
import { PFUSDC_ASSET_ID } from './utils.js';

const route = { profileHash: '11'.repeat(48), profile: { source_chain_id: 1, vault_address: `0x${'22'.repeat(20)}`, token_address: `0x${'33'.repeat(20)}` } };
const status = { asset_id: PFUSDC_ASSET_ID, issuer: `pf${'44'.repeat(20)}`, finalized_epoch: 51, finalized_reserve_packet_hash: '55'.repeat(48), buckets: [{ bucket_id: '66'.repeat(48), source_domain: `erc20_bridge_vault:1:0x${'22'.repeat(20)}:0x${'33'.repeat(20)}`, policy_hash: '11'.repeat(48), status: 'active', outstanding_vault_bridge_atoms: 2_000_000 }] };

test('prepares an exact mainnet pfUSDC withdrawal from the unique governed bucket', () => {
  assert.equal(pfusdcWithdrawalCapacity({ status, route }).amountAtoms, 2_000_000n);
  const operation = preparePfusdcWithdrawal({ status, route, owner: `pf${'77'.repeat(20)}`, ethereumRecipient: `0x${'88'.repeat(20)}`, amountAtoms: 1_000_000 });
  assert.equal(operation.operation, 'vault_bridge_burn_to_redeem');
  assert.equal(operation.destination_ref, `evm-erc20:1:0x${'88'.repeat(20)}`);
  assert.equal(operation.bucket_id, '66'.repeat(48));
  assert.equal(operation.amount_atoms, 1_000_000);
});

test('fails closed when no unique active deployment-bound reserve bucket exists', () => {
  assert.throws(() => preparePfusdcWithdrawal({ status: { ...status, buckets: [] }, route, owner: `pf${'77'.repeat(20)}`, ethereumRecipient: `0x${'88'.repeat(20)}`, amountAtoms: 1 }), /No active Ethereum reserve/);
});

test('fails before signing when the active route cannot cover the requested amount', () => {
  assert.throws(() => preparePfusdcWithdrawal({ status, route, owner: `pf${'77'.repeat(20)}`, ethereumRecipient: `0x${'88'.repeat(20)}`, amountAtoms: 2_000_001 }), /currently available/);
});

test('recovers the newest unregistered burn by exact height, keeping the first tie', () => {
  const owner = `pf${'77'.repeat(20)}`;
  const older = {
    state: 'pending', owner, bucket_id: status.buckets[0].bucket_id,
    withdrawal_recipient: `0x${'88'.repeat(20)}`, amount_atoms: 1,
    burn_tx_id: 'aa'.repeat(48), created_at_height: '9007199254740992',
  };
  const newer = { ...older, burn_tx_id: 'bb'.repeat(48), created_at_height: '9007199254740993' };
  const recover = (redemptions, jobs = []) => recoverablePfusdcWithdrawal({
    status: { ...status, redemptions }, route, owner, jobs,
  }).burn_tx_id;

  assert.equal(recover([older, newer]), newer.burn_tx_id, '9007199254740993 must outrank 9007199254740992');
  assert.equal(recover([newer, older]), newer.burn_tx_id);
  assert.equal(recover([newer, older], [{ request: { burn_tx_id: newer.burn_tx_id } }]), older.burn_tx_id);

  const seven = { ...newer, created_at_height: 7 };
  const tie = { ...older, created_at_height: '007' };
  assert.equal(recover([tie, seven]), tie.burn_tx_id);
  assert.equal(recover([seven, tie]), seven.burn_tx_id);
  for (const height of [undefined, '8e2', '9x', [9], -1, 9007199254740992]) {
    const invalid = { ...older, created_at_height: height };
    assert.equal(recover([invalid, seven]), seven.burn_tx_id);
    assert.equal(recover([invalid, { ...seven, created_at_height: 0 }]), invalid.burn_tx_id);
  }
});

test('recovers only an unregistered pending burn bound to the current governed bucket', () => {
  const owner = `pf${'77'.repeat(20)}`;
  const currentBurn = '99'.repeat(48);
  const recoveryStatus = { ...status, redemptions: [
    { state: 'pending', owner, bucket_id: 'aa'.repeat(48), burn_tx_id: 'bb'.repeat(48), withdrawal_recipient: `0x${'cc'.repeat(20)}`, amount_atoms: 9_932_863, created_at_height: 1_000 },
    { state: 'settled', owner, bucket_id: '66'.repeat(48), burn_tx_id: 'dd'.repeat(48), withdrawal_recipient: `0x${'ee'.repeat(20)}`, amount_atoms: 1, created_at_height: 1_001 },
    { state: 'pending', owner, bucket_id: '66'.repeat(48), burn_tx_id: currentBurn, withdrawal_recipient: `0x${'88'.repeat(20)}`, amount_atoms: 481_552, created_at_height: 999 },
  ] };
  const recovery = recoverablePfusdcWithdrawal({ status: recoveryStatus, route, owner, jobs: [] });
  assert.deepEqual(recovery, {
    burn_tx_id: currentBurn,
    owner,
    ethereum_recipient: `0x${'88'.repeat(20)}`,
    amount_atoms: '481552',
    asset_id: PFUSDC_ASSET_ID,
  });
  assert.equal(recoverablePfusdcWithdrawal({ status: recoveryStatus, route, owner, jobs: [{ request: { burn_tx_id: currentBurn } }] }), null);
});
