"""Offline regression tests for storage campaign round aggregation."""

import copy
import json
from pathlib import Path
import runpy
import tempfile
import unittest


RUNNER = (
    Path(__file__).resolve().parents[2] / "benchmarks/storage-scaling/run_campaign.py"
)
METRICS = (
    "wallet_to_finality_ms",
    "admitted_to_finality_ms",
    "consensus_round_ms",
    "refresh_account_tx_index_ms",
)


class StorageCampaignCheckSummaryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runner = runpy.run_path(str(RUNNER))
        cls.aggregate = staticmethod(runner["aggregate_round_reports"])

    def aggregate_two_rounds(self, second_checks):
        reports = [
            {
                "status": "passed",
                "checks": {"finalized": True, **checks},
                "iterations": [{"iteration": 1, **dict(zip(METRICS, values))}],
            }
            for checks, values in (
                ({"consistent": True}, (2, 4, 6, 8)),
                (second_checks, (4, 8, 12, 16)),
            )
        ]
        original = copy.deepcopy(reports)
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "report.json"
            iterations_path = Path(directory) / "iterations.jsonl"
            combined = self.aggregate(reports, report_path, iterations_path)
            saved = json.loads(report_path.read_text(encoding="utf-8"))
            rows = [
                json.loads(line)
                for line in iterations_path.read_text(encoding="utf-8").splitlines()
            ]
        self.assertEqual(reports, original)
        self.assertEqual(saved, combined)
        return combined, saved, rows

    def test_false_combined_check_is_not_reported_passed(self):
        for case, checks in (("false", {"consistent": False}), ("omitted", {})):
            with self.subTest(second_round_check=case):
                combined, saved, _ = self.aggregate_two_rounds(checks)
                self.assertEqual(
                    combined["checks"], {"consistent": False, "finalized": True}
                )
                self.assertEqual(
                    (combined["status"], saved["status"]), ("failed", "failed")
                )

    def test_all_true_combined_checks_preserve_passing_summary(self):
        combined, saved, rows = self.aggregate_two_rounds({"consistent": True})
        self.assertEqual(combined["checks"], {"consistent": True, "finalized": True})
        self.assertEqual((combined["status"], saved["status"]), ("passed", "passed"))
        self.assertEqual(combined["config"]["rounds"], 2)
        self.assertEqual(rows, combined["iterations"])
        self.assertEqual([row["iteration"] for row in rows], [1, 2])
        for metric, minimum in zip(METRICS, (2, 4, 6, 8)):
            with self.subTest(metric=metric):
                self.assertEqual([row[metric] for row in rows], [minimum, 2 * minimum])
                self.assertEqual(
                    combined["latency"][metric],
                    {
                        "count": 2,
                        "min_ms": minimum,
                        "p50_ms": minimum,
                        "p95_ms": 2 * minimum,
                        "p99_ms": 2 * minimum,
                        "max_ms": 2 * minimum,
                        "mean_ms": 1.5 * minimum,
                    },
                )
