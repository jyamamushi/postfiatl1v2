import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ci-test-job-time-warning"


class CiJobTimeWarningTests(unittest.TestCase):
    def run_warning(self, *, now, started_at=None):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            fake_date = directory / "date"
            fake_date.write_text(
                f'#!/bin/sh\n[ "$#" = 1 ] && [ "$1" = +%s ] || exit 1\nprintf "%s\\n" {now}\n',
                encoding="utf-8",
            )
            fake_date.chmod(0o700)
            summary = directory / "summary.md"
            summary.touch()
            env = {
                "PATH": f"{directory}{os.pathsep}{os.defpath}",
                "GITHUB_JOB": "test-job",
                "GITHUB_STEP_SUMMARY": str(summary),
            }
            if started_at is not None:
                env["JOB_STARTED_AT"] = str(started_at)
            result = subprocess.run(
                ["bash", str(SCRIPT), "120", "90"],
                env=env,
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result, summary.read_text(encoding="utf-8").splitlines()

    def test_ci_job_warns_one_second_above_the_threshold(self):
        started_at = 1_700_000_000
        display = "test-job took 90 minutes of 120"
        at_threshold, summary = self.run_warning(now=started_at + 5400, started_at=started_at)
        self.assertEqual(at_threshold.returncode, 0, at_threshold.stderr)
        self.assertEqual(at_threshold.stdout.splitlines(), [display])
        self.assertEqual(summary, [])

        above_threshold, summary = self.run_warning(now=started_at + 5401, started_at=started_at)
        self.assertEqual(above_threshold.returncode, 0, above_threshold.stderr)
        self.assertEqual(
            above_threshold.stdout.splitlines(),
            [display, f"::warning title=Test job close to its limit::{display}"],
        )
        self.assertEqual(
            summary,
            ["Warning: `test-job` took 90 minutes of its 120-minute limit (warning above 90)."],
        )

    def test_ci_job_without_start_time_does_not_warn(self):
        result, summary = self.run_warning(now=1_700_005_401)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "JOB_STARTED_AT is not set, so the job's time is unknown")
        self.assertEqual(summary, [])
