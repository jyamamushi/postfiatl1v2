"""The one-shot TCP response cap counts wire bytes across reads, including LF."""

import json
import socket
import unittest
from unittest.mock import patch

from postfiat_rpc import PostFiatRpcClient, RpcProtocolError
from postfiat_rpc.client import RPC_VERSION


def encode_frame(response):
    return json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n"


class TcpResponseByteBudgetTests(unittest.TestCase):
    def test_fragmented_response_byte_cap(self):
        client = PostFiatRpcClient("127.0.0.1:1234", response_byte_cap=1024)
        for size in (1023, 1024, 1025):
            response = {"version": RPC_VERSION, "id": "budget", "ok": True, "result": "€"}
            response["result"] += "x" * (size - len(encode_frame(response)))
            frame = encode_frame(response)
            self.assertEqual(len(frame), size)
            euro = frame.index("€".encode("utf-8"))

            for split in (1, euro + 1, euro + 2, size - 1):
                with self.subTest(size=size, split=split), patch(
                    "socket.create_connection"
                ) as connect:
                    connection = connect.return_value
                    stream = connection.__enter__.return_value
                    stream.recv.side_effect = [frame[:split], frame[split:], b""]

                    if size <= 1024:
                        actual = client.call_response("status", request_id="budget")
                        self.assertEqual(actual, response)
                        self.assertEqual(stream.recv.call_count, 3)  # Read through EOF.
                    else:
                        with self.assertRaisesRegex(RpcProtocolError, r"byte cap 1024\b"):
                            client.call_response("status", request_id="budget")
                        self.assertEqual(stream.recv.call_count, 2)  # Reject before EOF.

                    connect.assert_called_once()
                    stream.sendall.assert_called_once()
                    request = json.loads(stream.sendall.call_args.args[0])
                    self.assertEqual(request["id"], response["id"])
                    stream.shutdown.assert_called_once_with(socket.SHUT_WR)
                    connection.__exit__.assert_called_once()
