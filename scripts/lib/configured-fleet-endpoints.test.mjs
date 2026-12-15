import assert from 'node:assert/strict';
import test from 'node:test';
import { configuredFleetEndpoints } from './configured-fleet-endpoints.mjs';

const invalidPort = { message: 'VALIDATOR_RPC_PORTS contains an invalid port' };

test('reject rounded fractional ports', () => {
  assert.throws(() => configuredFleetEndpoints({
    VALIDATOR_HOSTS: 'first,second',
    VALIDATOR_RPC_PORTS: '80,443.00000000000000001',
  }), invalidPort, '443.00000000000000001 must not round to 443');
});

test('reject non-decimal syntax and out-of-range ports', () => {
  for (const port of ['1e3', '0x50', '+80', '0', '65536']) {
    assert.throws(() => configuredFleetEndpoints({
      VALIDATOR_HOSTS: 'first',
      VALIDATOR_RPC_PORTS: port,
    }), invalidPort, port);
  }
});

test('trim decimal ports and preserve host order', () => {
  assert.deepEqual(configuredFleetEndpoints({
    VALIDATOR_HOSTS: ' third, first, second ',
    VALIDATOR_RPC_PORTS: ' 1 , 0080 , 65535 ',
  }), { hosts: ['third', 'first', 'second'], ports: [1, 80, 65535] });
});

test('preserve empty entry and length mismatch diagnostics', () => {
  assert.throws(() => configuredFleetEndpoints({
    VALIDATOR_HOSTS: 'first,second',
    VALIDATOR_RPC_PORTS: '80, ',
  }), { message: 'VALIDATOR_RPC_PORTS contains an empty entry' });
  assert.throws(() => configuredFleetEndpoints({
    VALIDATOR_HOSTS: 'first,second',
    VALIDATOR_RPC_PORTS: '80',
  }), { message: 'VALIDATOR_HOSTS and VALIDATOR_RPC_PORTS length mismatch' });
});
