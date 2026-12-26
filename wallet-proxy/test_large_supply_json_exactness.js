'use strict';

const assert = require('node:assert/strict');
const {
    parseJsonPreservingUnsafeIntegers,
    parseJsonWithBigInts,
    stringifyJsonWithBigInts,
} = require('./json-exact');
const { create: createRpcRouting } = require('./rpc-routing');

// 1. Exact decimal string preservation above Number.MAX_SAFE_INTEGER.
{
    const raw = '{"ok":true,"result":{"balance":99999999999999999,"supply":100000000000000000,"safe":9007199254740991,"ratio":1.25,"note":"99999999999999999"}}';
    const parsed = parseJsonPreservingUnsafeIntegers(raw);
    assert.equal(parsed.result.balance, '99999999999999999');
    assert.equal(parsed.result.supply, '100000000000000000');
    assert.equal(parsed.result.safe, 9007199254740991);
    assert.equal(parsed.result.ratio, 1.25);
    assert.equal(parsed.result.note, '99999999999999999');
}

// 2. BigInt round-trip emits exact unquoted JSON integers.
{
    const raw = '{"version":"postfiat-local-rpc-v1","id":"req-1","ok":true,"result":{"balance":99999999999999999,"supply":100000000000000000},"events":[]}';
    const parsed = parseJsonWithBigInts(raw);
    assert.equal(parsed.result.balance, 99_999_999_999_999_999n);
    assert.equal(parsed.result.supply, 100_000_000_000_000_000n);
    const reserialized = stringifyJsonWithBigInts(parsed);
    assert.equal(reserialized, raw);
}

// 3. addProxyRouteEvent preserves 100B PFT and 99,999,999,999.999999 PFT balances losslessly.
{
    const routing = createRpcRouting({
        RPC_FLEET: [{ validatorId: 'validator-0', host: '127.0.0.1', port: 18793 }],
        TCP_TIMEOUT_MS: 1000,
    });
    const upstreamLine = '{"version":"postfiat-local-rpc-v1","id":"web-1","ok":true,"result":{"address":"pf-whale","balance":99999999999999999,"supply":100000000000000000},"events":[]}';
    const routed = routing.addProxyRouteEvent(upstreamLine, {
        route_kind: 'sequenced_account_read',
        read_validator: 'validator-0',
        height: 42,
    });
    assert.match(routed, /"balance":99999999999999999/);
    assert.match(routed, /"supply":100000000000000000/);
    const parsed = parseJsonPreservingUnsafeIntegers(routed);
    assert.equal(parsed.result.balance, '99999999999999999');
    assert.equal(parsed.result.supply, '100000000000000000');
    assert.equal(parsed.proxy_route.read_validator, 'validator-0');
}

// 4. User strings must not be mistaken for internal BigInt tags.
{
    const vm = require('node:vm');
    const source = require('node:fs').readFileSync(require.resolve('./json-exact'), 'utf8');
    const sandbox = vm.createContext({ module: { exports: {} } });
    vm.runInContext(`
        const parse = JSON.parse;
        JSON.parse = (text, reviver) => parse(text, reviver && function (key, value) {
            return reviver.call(this, key, value);
        });
    `, sandbox);
    vm.runInContext(source, sandbox);

    for (const parse of [parseJsonWithBigInts, sandbox.module.exports.parseJsonWithBigInts]) {
        for (const tag of ['\\u005f_pftl_bigint__:42', '__pftl_bigint__:42']) {
            const raw = `{"items":["${tag}","__pftl_bigint_1__\\u003a7",9007199254740993,-9007199254740993,"9007199254740993",1.25]}`;
            const parsed = parse(raw);
            assert.equal(parsed.items[0], '__pftl_bigint__:42');
            assert.equal(parsed.items[1], '__pftl_bigint_1__:7');
            assert.equal(parsed.items[2], 9007199254740993n);
            assert.equal(parsed.items[3], -9007199254740993n);
            assert.equal(parsed.items[4], '9007199254740993');
            assert.equal(parsed.items[5], 1.25);
            assert.equal(stringifyJsonWithBigInts(parsed),
                '{"items":["__pftl_bigint__:42","__pftl_bigint_1__:7",9007199254740993,-9007199254740993,"9007199254740993",1.25]}');
        }
    }
}

console.log('large supply JSON exactness tests passed');
