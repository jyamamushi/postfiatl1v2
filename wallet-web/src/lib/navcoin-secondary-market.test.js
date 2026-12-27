import assert from 'node:assert/strict';
import test from 'node:test';

import { navDiscountPremiumBps, parseNavcoinSecondaryMarketData } from './navcoin-secondary-market.js';

const market = {
  routeId: 'pftl-a666-ethereum-wA666-usdc-v1',
  ethereumChainId: 1,
  wrappedToken: `0x${'11'.repeat(20)}`,
};

function payload(overrides = {}) {
  return {
    ok: true,
    schema: 'postfiat-navcoin-secondary-market-data-v1',
    route_id: market.routeId,
    ethereum_chain_id: 1,
    base_token: market.wrappedToken,
    quote_token: `0x${'22'.repeat(20)}`,
    pool_id: `0x${'12'.repeat(32)}`,
    spot_usdc_atoms_per_wa666: '768164',
    liquidity: '512125',
    ethereum_block_number: '25718670',
    observed_at_unix: 1786566000,
    ...overrides,
  };
}

test('secondary market data binds the live Ethereum pool to the governed NAV route', () => {
  const parsed = parseNavcoinSecondaryMarketData(payload(), market);
  assert.equal(parsed.spotUsdcAtoms, '768164');
  assert.equal(parsed.ethereumBlockNumber, '25718670');
  assert.equal(navDiscountPremiumBps(parsed.spotUsdcAtoms, '902480'), -1488n);
});

test('secondary market quantities require exact positive integer scalars', () => {
  for (const [field, output] of [
    ['spot_usdc_atoms_per_wa666', 'spotUsdcAtoms'],
    ['liquidity', 'liquidity'],
    ['ethereum_block_number', 'ethereumBlockNumber'],
  ]) {
    const parse = (value) => parseNavcoinSecondaryMarketData(payload({ [field]: value }), market);
    for (const value of [[7], Number.MAX_SAFE_INTEGER + 1, 0, '0', -1, '07', '1e3', 1.5, '1.5', true, false]) {
      assert.throws(() => parse(value), /unavailable/, `${field}=${JSON.stringify(value)}`);
    }
    assert.equal(parse('9007199254740993')[output], '9007199254740993');
    assert.equal(parse(42)[output], '42');
  }
});

test('secondary market data fails closed on route or token substitution', () => {
  assert.throws(() => parseNavcoinSecondaryMarketData(payload({ route_id: 'wrong' }), market), /identity/);
  assert.throws(() => parseNavcoinSecondaryMarketData(payload({ base_token: `0x${'34'.repeat(20)}` }), market), /token identity/);
});
