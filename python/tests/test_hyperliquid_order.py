import unittest
from itertools import permutations, product

from postfiat_rpc.hyperliquid import normalize_observation, observation_root


class HyperliquidOrderTest(unittest.TestCase):
    def test_tied_symbols_do_not_depend_on_feed_order(self):
        sizes = [("Z", "2.00"), ("Z", "1"), ("A", "3")]
        totals = [("B", "1.00"), ("B", "1"), ("A", "4")]
        positions = [
            {
                "position": {
                    "coin": coin,
                    "szi": size,
                    "positionValue": "3",
                    "unrealizedPnl": "0",
                    "marginUsed": "1",
                }
            }
            for coin, size in sizes
        ]
        balances = [
            {"coin": coin, "total": total, "hold": "0"} for coin, total in totals
        ]

        def observe(perps, spot, timestamp):
            return normalize_observation(
                "0xabc",
                {
                    "assetPositions": list(perps),
                    "marginSummary": {
                        "accountValue": "10",
                        "totalNtlPos": "9",
                        "totalMarginUsed": "3",
                    },
                    "withdrawable": "7",
                },
                {"balances": list(spot)},
                captured_at_unix=timestamp,
            )

        roots = set()
        pairs = product(permutations(positions), permutations(balances))
        for timestamp, (perps, spot) in enumerate(pairs, start=1):
            observation = observe(perps, spot, timestamp)
            rows = observation["perp"]["positions"]
            coins = observation["spot"]["balances"]
            self.assertEqual([p["coin"] for p in rows], ["A", "Z", "Z"])
            self.assertEqual([b["coin"] for b in coins], ["A", "B", "B"])
            self.assertCountEqual([(p["coin"], p["szi"]) for p in rows], sizes)
            self.assertCountEqual([(b["coin"], b["total"]) for b in coins], totals)
            roots.add(observation_root(observation))

        self.assertEqual(len(roots), 1)
        balances[0]["total"] = "2.00"
        self.assertNotIn(observation_root(observe(positions, balances, 1)), roots)
