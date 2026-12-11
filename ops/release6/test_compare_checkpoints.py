import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "compare_checkpoints", Path(__file__).with_name("compare-checkpoints.py")
)
compare_checkpoints = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare_checkpoints)


class CheckpointComparisonTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(node_id="validator-0", block_height=42, block_tip_hash="tip-42",
                        state_root="state-42", genesis_hash="genesis")
        self.args = SimpleNamespace(stores=Path("stores"), r5="r5", r6="r6", revision="r6-test")
        self.statuses = {
            "r5": dict(self.row, build_git_revision="ac91a1f4", finalize_lag=0),
            "r6": dict(self.row, build_git_revision=self.args.revision, finalize_lag=0),
        }
        checkpoint = dict(verified=True, checkpoint_height=42, checkpoint_block_hash="tip-42",
                          checkpoint_state_root="state-42", validator_count=6, quorum=5,
                          genesis_hash="genesis", certificate_id="certificate-42")
        self.checkpoints = {binary: checkpoint.copy() for binary in self.statuses}

    def compare(self):
        def cli(binary, store, command):
            self.assertEqual(store, self.args.stores / self.row["node_id"])
            if command == "status":
                return self.statuses[binary].copy()
            self.assertEqual(command, "verify-finalized-checkpoint")
            return self.checkpoints[binary].copy()

        with patch.object(compare_checkpoints, "cli", side_effect=cli):
            return compare_checkpoints.check(self.row, self.args)

    def test_checkpoint_comparison_checks_build_revision_without_fleet_field(self):
        self.assertNotIn("build_git_revision", self.row)
        with self.subTest(case="matching builds and checkpoints"):
            self.assertEqual(
                self.compare(),
                dict(node="validator-0", r5="ac91a1f4", r6="r6-test", height=42,
                     tip="tip-42", root="state-42", certificate="certificate-42", quorum=5,
                     full_status_except_build_equal=True, full_checkpoint_equal=True),
            )

        for binary, status in self.statuses.items():
            with self.subTest(case="wrong build revision", binary=binary):
                with patch.dict(status, build_git_revision="wrong-revision"):
                    with self.assertRaisesRegex(ValueError, r"^validator-0 status mismatch:") as error:
                        self.compare()
                    self.assertIn("'build_git_revision': 'wrong-revision'", str(error.exception))

    def test_compares_full_status_except_build_revision(self):
        self.statuses["r6"]["finalize_lag"] = 1
        with self.assertRaisesRegex(ValueError, r"^validator-0 release reports differ$"):
            self.compare()

    def test_compares_full_checkpoint_reports(self):
        self.checkpoints["r6"]["certificate_id"] = "other-certificate"
        with self.assertRaisesRegex(ValueError, r"^validator-0 release reports differ$"):
            self.compare()

    def test_checks_checkpoint_against_fleet_even_when_builds_agree(self):
        for checkpoint in self.checkpoints.values():
            checkpoint["checkpoint_state_root"] = "other-root"
        with self.assertRaisesRegex(ValueError, r"^validator-0 checkpoint failed$"):
            self.compare()
