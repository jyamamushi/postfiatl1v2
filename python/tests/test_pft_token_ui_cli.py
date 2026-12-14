"""Exercise timeout parsing and viewer startup without sockets or RPC."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from postfiat_rpc import pft_token, pft_token_ui


class PftTokenUiCliTests(unittest.TestCase):
    def setUp(self) -> None:
        sockets = patch("socket.socket", side_effect=AssertionError("unexpected socket"))
        sockets.start()
        self.addCleanup(sockets.stop)

    def test_invalid_timeout_never_constructs_server(self):
        for value in ("0", "-0.0", "-1", "nan", "inf", "-inf", "not-a-number", "1e309", "1e-9999"):
            with self.subTest(timeout=value):
                stderr = io.StringIO()
                with (
                    patch.object(
                        pft_token_ui, "PftTokenUiServer",
                        side_effect=AssertionError("invalid timeout reached server construction"),
                    ) as server,
                    patch.object(pft_token, "read_token_state") as read,
                    redirect_stderr(stderr),
                    self.assertRaises(SystemExit) as error,
                ):
                    pft_token_ui.main(["--record", "unused.json", f"--timeout={value}"])

                self.assertEqual(error.exception.code, 2)
                self.assertIn("--timeout", stderr.getvalue())
                self.assertIn("finite positive number", stderr.getvalue())
                server.assert_not_called()
                read.assert_not_called()

    def assert_viewer_forwards_timeout(self, timeout_args, expected):
        with (
            patch.object(pft_token_ui, "PftTokenUiServer") as make_server,
            patch.object(pft_token, "read_token_state") as read,
            redirect_stdout(io.StringIO()),
        ):
            server = make_server.return_value
            server.server_address = ("127.0.0.1", 8766)
            server.serve_forever.side_effect = lambda: server.reader()
            self.assertEqual(pft_token_ui.main(["--record", "unused.json", *timeout_args]), 0)

        make_server.assert_called_once()
        read.assert_called_once_with(
            pft_token.DEFAULT_RPC_URL, record="unused.json", token=None, treasury=None, timeout=expected
        )
        server.serve_forever.assert_called_once_with()
        server.server_close.assert_called_once_with()

    def test_positive_timeouts_reach_the_reader_and_close_the_server(self):
        for args, expected in ((["--timeout", "0.25"], 0.25), (["--timeout=1e2"], 100.0)):
            with self.subTest(args=args):
                self.assert_viewer_forwards_timeout(args, expected)

    def test_omitted_timeout_preserves_the_default(self):
        self.assert_viewer_forwards_timeout([], pft_token.TIMEOUT_SECONDS)
