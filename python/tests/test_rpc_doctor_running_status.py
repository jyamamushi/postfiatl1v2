import argparse
from pathlib import Path
import runpy
import unittest


DOCTOR = Path(__file__).resolve().parents[2] / "scripts" / "testnet-rpc-doctor"
ARGS = argparse.Namespace(height_lag_threshold=2, allow_write_capable=False)


def endpoint(height=21, status="running"):
    return {
        "ok": True,
        "node_status": status,
        "block_height": height,
        "chain_id": "fixture",
        "write_posture": "read_only",
    }


class RpcDoctorRunningStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = staticmethod(runpy.run_path(str(DOCTOR))["consistency_checks"])

    def test_missing_endpoint_status_cannot_pass_doctor(self):
        # Every other gate passes; the missing status alone must fail the doctor.
        omitted = endpoint()
        del omitted["node_status"]
        for label, incomplete in (("omitted", omitted), ("null", endpoint(status=None)),
                                  ("empty", endpoint(status=""))):
            with self.subTest(status=label):
                checks = self.check([endpoint(), incomplete], ARGS)
                self.assertEqual((checks["all_nodes_running"], checks["doctor_ok"]), (False, False))
                self.assertEqual(checks["height_lag"], 0)

    def test_two_running_endpoints_pass_at_height_lag_threshold(self):
        checks = self.check([endpoint(21), endpoint(23)], ARGS)
        self.assertTrue(checks["all_nodes_running"])
        self.assertTrue(checks["doctor_ok"])
        self.assertEqual(checks["height_lag"], 2)
        self.assertTrue(checks["height_lag_within_threshold"])

    def test_running_endpoints_still_fail_above_height_lag_threshold(self):
        checks = self.check([endpoint(21), endpoint(24)], ARGS)
        self.assertTrue(checks["all_nodes_running"])
        self.assertFalse(checks["doctor_ok"])
        self.assertEqual(checks["height_lag"], 3)
        self.assertFalse(checks["height_lag_within_threshold"])

    def test_non_running_status_cannot_pass_doctor(self):
        for status in ("stopped", "Running", "running "):
            with self.subTest(status=status):
                checks = self.check([endpoint(status=status), endpoint()], ARGS)
                self.assertFalse(checks["all_nodes_running"])
                self.assertFalse(checks["doctor_ok"])

    def test_no_endpoints_are_not_running(self):
        checks = self.check([], ARGS)
        self.assertEqual(checks["endpoint_count"], 0)
        self.assertFalse(checks["all_nodes_running"])
        self.assertFalse(checks["doctor_ok"])
