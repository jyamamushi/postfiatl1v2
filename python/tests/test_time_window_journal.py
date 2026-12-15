import io
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch


SCRIPT = Path(__file__).resolve().parents[2] / "ops/sol-public-node/time-window.py"


class TimeWindowJournalTest(unittest.TestCase):
    def setUp(self):
        ledger = Path(self.enterContext(TemporaryDirectory()))
        self.capture = ledger / "public-capture"
        self.capture.mkdir()
        self.slots = self.capture / "slots"
        self.journal = self.capture / "finality-112-135.jsonl"
        self.main = runpy.run_path(str(SCRIPT))["main"]
        self.slot = Mock(side_effect=[100, 100, 136])
        clock = Mock()
        clock.monotonic.return_value = 0
        clock.time_ns.side_effect = [1000, 2000]
        clock.sleep.side_effect = AssertionError("unexpected poll retry")
        self.enterContext(patch.dict(self.main.__globals__, slot=self.slot, time=clock))
        self.enterContext(patch.object(sys, "argv", [str(SCRIPT), "testnet", str(ledger), "8899"]))
        self.stdout = self.enterContext(patch.object(sys, "stdout", io.StringIO()))

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.capture.iterdir()}

    def check_collision(self):
        self.journal.write_bytes(b'{"finalized": 120}\n')
        before = self.snapshot()
        with self.assertRaises(FileExistsError):
            self.main()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.stdout.getvalue(), "")
        self.assertEqual(self.slot.call_count, 2)

    def test_existing_journal_preserves_previous_slots(self):
        self.slots.write_bytes(b"20 43\n")
        self.check_collision()

    def test_existing_journal_leaves_slots_absent(self):
        self.check_collision()

    def test_fresh_journal_records_finalized_observation(self):
        self.main()
        self.assertEqual(self.slots.read_bytes(), b"112 135\n")
        self.assertEqual(self.stdout.getvalue(), "armed 112..135 public=100 observer=100\n")
        self.assertEqual(self.slot.call_count, 3)
        self.assertEqual([json.loads(line) for line in self.journal.read_text().splitlines()],
                         [{"request_ns": 1000, "finalized": 136, "response_ns": 2000}])

    def test_skew_over_twenty_rejected_before_writes(self):
        self.slot.side_effect = [100, 121]
        with patch.object(sys, "stderr", io.StringIO()) as stderr, self.assertRaises(SystemExit) as exit_info:
            self.main()
        self.assertEqual(exit_info.exception.code, 1)
        self.assertIn("observer replay at 121, public finalized head 100", stderr.getvalue())
        self.assertEqual(self.snapshot(), {})
        self.assertEqual(self.stdout.getvalue(), "")
        self.assertEqual(self.slot.call_count, 2)
