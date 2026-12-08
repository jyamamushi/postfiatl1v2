# Replay a NAVGuard observation locally

This prototype uses the upstream Uniswap v4 `PoolManager` and the existing [`NAVGuardHook` recorder](../../src/NAVGuardHook.sol). The forwarder accepts `afterSwap` only from its manager. It forwards the pool ID, signed token amounts, static fee, active liquidity, and a fixed NAV of $1.25 per unit of token0. It does not change the swap's balance delta. Both mock tokens have 18 decimals. There is no oracle or deployment script.

## Reproduce the test

Use Foundry 1.10.1 and Solidity 0.8.26. Put `forge` on `PATH` and set `SOLC` to the absolute path of the Solidity compiler. The Linux x86-64 binary is `solc-linux-amd64-v0.8.26+commit.8a97fa7a` in the [official release index](https://binaries.soliditylang.org/linux-amd64/list.json). Its SHA-256 is `d5f23436f443edb85d8e76906d12f0a86ce0490e7663a9e608efeb7a93f149ef`.

Run the following from the root of a fresh checkout. Git downloads dependencies; Forge runs offline and needs no RPC URL or wallet.

```sh
cd crates/ethereum-contracts/prototypes/navguard-one-swap
git init -q lib/v4-core
git -C lib/v4-core fetch --no-tags --depth 1 https://github.com/Uniswap/v4-core.git e50237c43811bd9b526eff40f26772152a42daba
git -C lib/v4-core checkout --detach FETCH_HEAD
test "$(git -C lib/v4-core rev-parse HEAD)" = e50237c43811bd9b526eff40f26772152a42daba
git -C lib/v4-core submodule update --init --depth 1 lib/forge-std lib/solmate
test "$(git -C lib/v4-core/lib/forge-std rev-parse HEAD)" = 1de6eecf821de7fe2c908cc48d3ab3dced20717f
test "$(git -C lib/v4-core/lib/solmate rev-parse HEAD)" = 4b47a19038b798b4a33d9749d25e570443520647
forge --version
"$SOLC" --version
forge test --offline --use "$SOLC" --color never -vv
forge fmt --check src test
```

Expect one passing test and no formatting diff. The test counts one `Initialize` and one `Swap` event from the same `PoolManager`. It compares both event IDs and the recorder's stored pool ID against the independently encoded `PoolKey`, then checks that the observation count went from 0 to 1. The output shows both pool IDs, the observation hash, and the fixed NAV in USD scaled by `1e8`.
