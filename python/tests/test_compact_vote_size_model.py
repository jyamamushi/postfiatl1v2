"""Offline CLI regression tests for scripts/compact-vote-size-model."""

import contextlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

MODEL = Path(__file__).resolve().parents[2] / "scripts" / "compact-vote-size-model"


def block(validators):
    return {
        "header": {
            "certificate": {"validators": [f"validator-{i}" for i in range(validators)], "votes": [{}]},
            "certificate_id": "fixture",
            "consensus_v2_commit": {
                "prepare_qc": {"votes": [{}]},
                "precommit_qc": {"votes": [{}]},
                "proposal": {"signature": {}},
            },
        },
    }


def invoke(main, *args):
    with contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
        status = main([str(arg) for arg in args])
    return status, stdout.getvalue(), stderr.getvalue()


class CompactVoteSizeModelTest(unittest.TestCase):
    def test_empty_store_names_path_without_partial_json(self):
        main = runpy.run_path(str(MODEL))["main"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            empty_log = root / "empty log.jsonl"
            empty_log.touch()
            empty_store = root / "empty-store"
            empty_store.mkdir()
            (empty_store / "blocks.json").write_text('{"blocks": []}', encoding="utf-8")
            populated = root / "populated.json"
            populated.write_text(json.dumps(block(1)), encoding="utf-8")

            for args, empty in (
                ((empty_log, "--json"), empty_log),
                ((populated, empty_log, populated, "--json"), empty_log),
                ((populated, empty_store), empty_store),
            ):
                with self.subTest(args=args):
                    status, stdout, stderr = invoke(main, *args)
                    self.assertNotEqual(status, 0)
                    self.assertEqual(stdout, "")
                    self.assertIn(str(empty), stderr)
                    self.assertIn("no blocks", stderr.lower())
                    self.assertNotIn("Traceback", stderr)

    def test_populated_stores_use_last_blocks_and_last_store_fallback(self):
        main = runpy.run_path(str(MODEL))["main"]
        matching, fallback = block(6), block(1)
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "blocks.json"
            last = Path(directory) / "fallback.json"
            first.write_text(json.dumps({"blocks": [block(2), matching]}), encoding="utf-8")
            last.write_text(json.dumps(fallback), encoding="utf-8")

            # Skip only the expensive frame-limit sweep; run the other calculations.
            with patch.dict(main.__globals__, first_n_over=lambda *args, **kwargs: 16):
                status, stdout, stderr = invoke(main, first, last, "--json")
                self.assertEqual((status, stderr), (0, ""))
                report = json.loads(stdout)
                self.assertEqual(set(report), {"checks", "options", "decisions", "frame"})
                self.assertEqual(
                    [(row["validators"], row["measured"]) for row in report["checks"]],
                    [(n, len(json.dumps(record, separators=(",", ":")).encode("utf-8")))
                     for n, record in ((1, fallback), (6, matching))],
                )
                self.assertEqual(len(report["options"]), 6)
                self.assertEqual(len(report["decisions"]), 6)
                self.assertEqual(len(report["frame"]), 12)

                # Extending a field in the last store changes only sizes using that fallback.
                fallback["header"]["certificate_id"] += "-longer"
                last.write_text(json.dumps(fallback), encoding="utf-8")
                status, stdout, stderr = invoke(main, first, last, "--json")
                self.assertEqual((status, stderr), (0, ""))
                for before, after in zip(report["options"], json.loads(stdout)["options"], strict=True):
                    with self.subTest(scheme=before["scheme"], validators=before["validators"]):
                        delta = 0 if before["validators"] == 6 else len("-longer")
                        for fmt in ("today", "b", "c"):
                            self.assertEqual(after[fmt] - before[fmt], delta)
