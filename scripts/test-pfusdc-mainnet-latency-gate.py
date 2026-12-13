#!/usr/bin/env python3

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).with_name("pfusdc-mainnet-latency-gate.py")
SPEC = importlib.util.spec_from_file_location("pfusdc_mainnet_latency_gate", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def summary() -> dict:
    return {
        "schema": gate.SUMMARY_SCHEMA,
        "legs": {
            "ethereum_deposit": {"status": "PASS", "deposit_block": 1},
            "ingress_finality_proof": {"status": "PASS"},
            "pftl_claim": {"status": "PASS"},
            "pftl_burn": {"status": "PASS"},
            "pftl_egress_proof": {"status": "PASS"},
            "ethereum_withdrawal": {
                "status": "PASS",
                "ethereum_block": 2,
                "replay_rejected": True,
            },
        },
        "terminal_state": {"campaign_conservation_residual_delta_atoms": 0},
    }


class LatencyGateTests(unittest.TestCase):
    def test_1500_seconds_passes(self) -> None:
        report = gate.measure_report(summary(), 100, 1600)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["elapsed_seconds"], 1500)

    def test_1501_seconds_fails(self) -> None:
        report = gate.measure_report(summary(), 100, 1601)
        self.assertEqual(report["verdict"], "FAIL")

    def test_measure_report_output_handles_local_io(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            summary_path = root / "summary.json"
            summary_path.write_text(json.dumps(summary()), encoding="utf-8")
            command = [
                sys.executable, str(SCRIPT), "measure", "--summary", str(summary_path),
                "--deposit-timestamp", "100", "--withdrawal-timestamp", "1600",
            ]
            stdout_only = subprocess.run(command, capture_output=True, timeout=10)
            self.assertEqual(stdout_only.returncode, 0, stdout_only.stderr)
            self.assertEqual(stdout_only.stderr, b"")
            self.assertEqual(
                stdout_only.stdout.decode("utf-8"),
                json.dumps(gate.measure_report(summary(), 100, 1600), indent=2, sort_keys=True)
                + "\n",
            )
            self.assertEqual(set(root.iterdir()), {summary_path})

            output = root / "report.json"
            unrelated = root / "report.json.tmp"
            unrelated.write_bytes(b"not this writer's file")
            output.write_bytes(b"previous report")
            report = {"z": "café", "a": 1}
            rendered = b'{\n  "a": 1,\n  "z": "caf\\u00e9"\n}\n'
            gate.write_report(report, output)
            self.assertEqual(output.read_bytes(), rendered)
            self.assertEqual(unrelated.read_bytes(), b"not this writer's file")
            self.assertEqual(set(root.iterdir()), {summary_path, output, unrelated})

            attempted = []

            def fail_replace(source: Path, target: Path) -> None:
                self.assertEqual(source.parent, output.parent)
                self.assertEqual(source.read_bytes(), rendered)
                self.assertEqual(target, output)
                self.assertEqual(output.read_bytes(), b"previous report")
                attempted.append(source)
                raise OSError("replacement denied")

            output.write_bytes(b"previous report")
            with patch.object(Path, "replace", autospec=True, side_effect=fail_replace):
                for _ in range(2):
                    with self.assertRaisesRegex(OSError, "replacement denied"):
                        gate.write_report(report, output)
                    self.assertEqual(output.read_bytes(), b"previous report")
                    self.assertEqual(unrelated.read_bytes(), b"not this writer's file")
                    self.assertEqual(set(root.iterdir()), {summary_path, output, unrelated})
            self.assertEqual(len(set(attempted)), 2)

            invalid_parent = subprocess.run(
                [*command, "--output", str(output / "child.json")],
                capture_output=True, timeout=10,
            )
            self.assertEqual(invalid_parent.returncode, 2, invalid_parent.stderr)
            self.assertEqual(invalid_parent.stdout, b"")
            diagnostic = invalid_parent.stderr.decode("utf-8").splitlines()
            self.assertEqual(len(diagnostic), 1)
            self.assertTrue(diagnostic[0].startswith("pfUSDC mainnet latency gate failed closed: "))
            self.assertNotIn("Traceback", diagnostic[0])
            self.assertEqual(output.read_bytes(), b"previous report")

    def test_replay_must_be_rejected(self) -> None:
        value = summary()
        value["legs"]["ethereum_withdrawal"]["replay_rejected"] = False
        with self.assertRaises(gate.GateError):
            gate.measure_report(value, 100, 200)

    def test_conservation_must_be_exact(self) -> None:
        value = summary()
        value["terminal_state"]["campaign_conservation_residual_delta_atoms"] = 1
        with self.assertRaises(gate.GateError):
            gate.measure_report(value, 100, 200)

    def test_all_legs_must_pass(self) -> None:
        value = summary()
        value["legs"]["pftl_claim"]["status"] = "FAIL"
        with self.assertRaises(gate.GateError):
            gate.measure_report(value, 100, 200)

    def test_reversed_timestamps_fail_closed(self) -> None:
        with self.assertRaises(gate.GateError):
            gate.measure_report(summary(), 200, 100)

    def test_fresh_checkpoint_passes(self) -> None:
        self.assertEqual(gate.preflight_report(326, 326)["verdict"], "PASS")
        self.assertEqual(gate.preflight_report(326, 325)["verdict"], "PASS")

    def test_stale_checkpoint_fails(self) -> None:
        self.assertEqual(gate.preflight_report(326, 324)["verdict"], "FAIL")

    def test_verifier_cannot_be_ahead(self) -> None:
        with self.assertRaises(gate.GateError):
            gate.preflight_report(325, 326)


if __name__ == "__main__":
    unittest.main()
