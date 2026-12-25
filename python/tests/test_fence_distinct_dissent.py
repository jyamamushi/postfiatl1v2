import unittest
from itertools import combinations

from postfiat_rpc.fastpay_fence_status import FenceStatusRefused
from test_fastpay_fence_status import check, status


class DistinctFenceDissentTests(unittest.TestCase):
    def test_conflict_counts_distinct_validators_across_digests(self) -> None:
        quorum = [status(i) for i in range(5)]
        signers = sorted(row["validator_id"] for row in quorum)
        accepted = refused = 0

        for size in (4, 5):
            for members in combinations(range(6), size):
                # Each digest has four votes. Only their union can reach five.
                opposing = [dict(status(i), fence_digest="77" * 48) for i in members[:4]]
                opposing += [dict(status(i), fence_digest="88" * 48) for i in members[-4:]]
                duplicate = dict(opposing[0])
                rows = quorum + opposing + [duplicate]
                for ordered in (rows, rows[::-1]):
                    if size == 5:
                        with self.assertRaises(FenceStatusRefused) as conflict:
                            check(ordered)
                        self.assertEqual(conflict.exception.reason, "conflicting")
                        refused += 1
                        continue

                    try:
                        result = check(ordered)
                    except FenceStatusRefused as exc:
                        self.fail(f"Four dissenters {members} incorrectly vetoed the quorum: {exc.reason}")
                    self.assertEqual(result["decision"], "cancelled")
                    self.assertEqual(result["fence_digest"], quorum[0]["fence_digest"])
                    self.assertEqual(result["signers"], signers)
                    self.assertCountEqual(result["contradicting"], opposing)
                    self.assertEqual(
                        result["invalid"],
                        [{"validator_id": duplicate["validator_id"], "reason": "duplicate_validator"}],
                    )
                    accepted += 1

        self.assertEqual((accepted, refused), (30, 12))
