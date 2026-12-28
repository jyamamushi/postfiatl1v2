import assert from 'node:assert/strict';
import test from 'node:test';

import { buildNavcoinReturnBurnCalldata, createNavcoinReturnJob, loadNavcoinReturnJobs } from './navcoin-return-relay.js';

test('return activity discovery is recipient-scoped and authenticated', async () => {
  const previousFetch = globalThis.fetch;
  let captured;
  globalThis.fetch = async (url, options) => {
    captured = { url, options };
    return new Response(JSON.stringify({ ok: true, jobs: [] }), { status: 200, headers: { 'content-type': 'application/json' } });
  };
  try {
    await loadNavcoinReturnJobs('pftl-qnav-ethereum-wqnav-qusd-v1', `pf${'66'.repeat(20)}`, 'session-secret', 9);
    assert.match(captured.url, /pftl_recipient=pf6666/);
    assert.match(captured.url, /limit=9/);
    assert.equal(captured.options.headers.Authorization, 'Bearer session-secret');
  } finally { globalThis.fetch = previousFetch; }
});

test('return burns reject rounded numbers but preserve exact atom amounts', () => {
  const encode = amountAtoms => buildNavcoinReturnBurnCalldata({
    amountAtoms, pftlRecipient: `pf${'66'.repeat(20)}`,
    nativeNavAssetId: '77'.repeat(48), returnNonce: '88'.repeat(32),
  });
  const atoms = '9007199254740993';
  assert.throws(() => encode(Number(atoms)), /safe integer/);
  const exact = encode(atoms);
  assert.equal(exact.slice(10, 74), '20000000000001'.padStart(64, '0'));
  assert.equal(encode(9007199254740993n), exact);
  assert.equal(encode(Number.MAX_SAFE_INTEGER), encode('9007199254740991'));
});

test('return burn calldata exactly matches the deployed Solidity ABI', () => {
  const calldata = buildNavcoinReturnBurnCalldata({
    amountAtoms: '5000000',
    pftlRecipient: 'pf2ddefa436ad1ccc40b61e26409b334ace71b9fb2',
    nativeNavAssetId: '521c6c630bb48d4a37ab4a7bd4900dd2caa2d9e99499e452da3c7ce75b3d74b62d20e18555642bec32174498cbee5e2c',
    returnNonce: '11'.repeat(32),
  });
  assert.equal(calldata, '0xf34c595b00000000000000000000000000000000000000000000000000000000004c4b40000000000000000000000000000000000000000000000000000000000000008000000000000000000000000000000000000000000000000000000000000000e01111111111111111111111111111111111111111111111111111111111111111000000000000000000000000000000000000000000000000000000000000002a706632646465666134333661643163636334306236316532363430396233333461636537316239666232000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000030521c6c630bb48d4a37ab4a7bd4900dd2caa2d9e99499e452da3c7ce75b3d74b62d20e18555642bec32174498cbee5e2c00000000000000000000000000000000');
});

test('return relay request is authenticated and carries no custody material', async () => {
  const previousFetch = globalThis.fetch;
  let request;
  globalThis.fetch = async (_url, options) => {
    request = options;
    return new Response(JSON.stringify({ ok: true, job_id: `0x${'22'.repeat(32)}`, status: 'queued' }), {
      status: 202, headers: { 'content-type': 'application/json' },
    });
  };
  try {
    await createNavcoinReturnJob({
      routeId: 'pftl-qnav-ethereum-wqnav-qusd-v1', routeConfigDigest: '33'.repeat(48),
      transactionHash: `0x${'44'.repeat(32)}`, ethereumSender: `0x${'55'.repeat(20)}`,
      pftlRecipient: `pf${'66'.repeat(20)}`, nativeNavAssetId: '77'.repeat(48),
      amountAtoms: '5000000', returnNonce: '88'.repeat(32), proxyAuthToken: 'session-secret',
    });
    assert.equal(request.headers.Authorization, 'Bearer session-secret');
    assert.ok(!request.body.includes('session-secret'));
  } finally {
    if (previousFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = previousFetch;
  }
});
