import io
import socket
import unittest
from contextlib import redirect_stderr
from unittest.mock import MagicMock, patch

from postfiat_rpc.client import Endpoint
from postfiat_rpc.rpc_probe import RpcProbeError, main, rpc_probe
from test_rpc_probe import STATUS_REPLY


class ProbeDeadlineTests(unittest.TestCase):
    def test_invalid_timeout_is_rejected_before_probe(self):
        for value in (float("nan"), float("inf"), float("-inf"), 0, -1):
            with (
                self.subTest(timeout=value),
                patch("postfiat_rpc.rpc_probe.time.monotonic", return_value=10) as clock,
                patch("postfiat_rpc.rpc_probe._connect_first_reachable",
                      side_effect=ValueError("connector reached")) as connect,
                redirect_stderr(io.StringIO()) as stderr,
            ):
                with self.assertRaises(ValueError) as error:
                    rpc_probe(Endpoint("localhost", 27650), value)
                code = main(["--endpoint", "localhost:27650", f"--timeout-seconds={value}"])
                connect.assert_not_called()
                clock.assert_not_called()
                self.assertIn("timeout_seconds", str(error.exception))
                self.assertEqual(code, 1)
                self.assertIn("timeout_seconds", stderr.getvalue())

    def test_deadline_and_round_trip_share_completion_time(self):
        endpoint = Endpoint("localhost", 27650)
        for finish, expected_ms in ((10.75, 750), (11, 1000), (11.25, None)):
            stream = MagicMock()
            stream.__enter__.return_value = stream
            stream.recv.return_value = STATUS_REPLY
            with (
                self.subTest(finish=finish),
                patch("postfiat_rpc.rpc_probe._connect_first_reachable", return_value=stream),
                patch("postfiat_rpc.rpc_probe.time.monotonic", side_effect=[10, 10.1, 10.2, finish, 12]),
            ):
                if expected_ms is None:
                    with self.assertRaisesRegex(RpcProbeError, "timeout"):
                        rpc_probe(endpoint, 1)
                else:
                    self.assertEqual(rpc_probe(endpoint, 1).round_trip_ms, expected_ms)
                stream.sendall.assert_called_once()
                stream.shutdown.assert_called_once_with(socket.SHUT_WR)
