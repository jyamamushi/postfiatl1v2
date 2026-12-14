from __future__ import annotations

import unittest
from unittest.mock import patch

from postfiat_rpc.wan_preflight import (
    ValidatorEndpoint,
    collect_rpc_preflight,
    default_validator_endpoints,
    summarize_preflight,
)


def entry(
    validator_id: str,
    *,
    height: int = 10,
    root: str = "root-a",
    tip: str = "tip-a",
    pending: int = 0,
    reachable: bool = True,
    finality: bool = True,
) -> dict:
    return {
        "validator_id": validator_id,
        "reachable": reachable,
        "status": {
            "ok": reachable,
            "result": {
                "block_height": height,
                "block_tip_hash": tip,
                "state_root": root,
            },
        },
        "server_info": {
            "ok": reachable,
            "result": {
                "rpc": {
                    "read_only": False,
                    "mempool_submit_finality_enabled": finality,
                }
            },
        },
        "mempool_status": {"summary": {"total": pending}},
    }


class WanPreflightTests(unittest.TestCase):
    @patch("postfiat_rpc.wan_preflight.PostFiatRpcClient")
    def test_failed_mempool_read_reports_unknown_not_zero(self, client_factory) -> None:
        endpoint = ValidatorEndpoint("validator-fixture", "validator.invalid", 12345)
        client = client_factory.return_value
        client.status.return_value = {"block_height": 10}
        client.server_info.return_value = {"rpc": {"read_only": True}}
        tx_ids = [f"fixture-tx-{i}" for i in range(22)]

        with self.subTest(read="failed"):
            client.mempool_status.side_effect = RuntimeError("synthetic read failure")
            [report] = collect_rpc_preflight([endpoint], timeout_seconds=1)

            self.assertIsNone(report["mempool_status"]["summary"]["total"])
            self.assertEqual({}, report["mempool_status"]["summary"]["queues"])
            self.assertIs(report["reachable"], False)
            self.assertEqual("synthetic read failure", report["mempool_status"]["error"])

        with self.subTest(read="empty"):
            client.mempool_status.side_effect = None
            client.mempool_status.return_value = {"ready": []}
            [report] = collect_rpc_preflight([endpoint], timeout_seconds=1)

            self.assertEqual(0, report["mempool_status"]["summary"]["total"])
            self.assertIs(report["reachable"], True)

        with self.subTest(read="nonempty"):
            client.mempool_status.return_value = {
                "ready": [{"tx_id": tx_id} for tx_id in tx_ids],
                "deferred": [{"tx_id": "fixture-deferred"}],
            }
            [report] = collect_rpc_preflight([endpoint], timeout_seconds=1)

            self.assertEqual(
                {
                    "total": 23,
                    "queues": {
                        "ready": {"count": 22, "tx_ids": tx_ids[:20]},
                        "deferred": {"count": 1, "tx_ids": ["fixture-deferred"]},
                    },
                },
                report["mempool_status"]["summary"],
            )
            self.assertIs(report["reachable"], True)

    def test_default_preflight_never_silently_targets_live_infrastructure(self) -> None:
        endpoints = default_validator_endpoints()
        self.assertEqual(6, len(endpoints))
        self.assertTrue(all(endpoint.host == "127.0.0.1" for endpoint in endpoints))

    def test_summarize_preflight_green_when_fleet_is_converged(self) -> None:
        entries = [entry(f"validator-{idx}") for idx in range(6)]

        summary = summarize_preflight(entries)

        self.assertTrue(summary["healthy"])
        self.assertEqual(summary["largest_ledger_group"], 6)
        self.assertEqual(summary["red_reasons"], [])

    def test_summarize_preflight_red_for_stale_validator_and_pending_mempool(self) -> None:
        entries = [entry(f"validator-{idx}") for idx in range(6)]
        entries[1] = entry("validator-1", height=9, root="old-root", tip="old-tip", pending=1)

        summary = summarize_preflight(entries)

        self.assertFalse(summary["healthy"])
        reasons = "\n".join(summary["red_reasons"])
        self.assertIn("ledger divergence", reasons)
        self.assertIn("validator-1=1", reasons)

    def test_summarize_preflight_red_when_finality_is_disabled(self) -> None:
        entries = [entry(f"validator-{idx}") for idx in range(6)]
        entries[4] = entry("validator-4", finality=False)

        summary = summarize_preflight(entries)

        self.assertFalse(summary["healthy"])
        self.assertIn("finality RPC disabled: validator-4", summary["red_reasons"])


if __name__ == "__main__":
    unittest.main()
