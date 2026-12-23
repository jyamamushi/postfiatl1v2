import json
import socket
import unittest
from unittest import mock

from postfiat_rpc.client import RPC_VERSION, RpcProtocolError
from postfiat_rpc.persistent_client import PersistentPostFiatRpcClient
from test_persistent_client import ScriptedStream, envelope


class RpcChunkBoundaryTests(unittest.TestCase):
    def test_every_split_and_truncated_prefix(self) -> None:
        response = {
            "version": RPC_VERSION,
            "id": "first",
            "ok": True,
            "result": {"currency": "€"},
        }
        frame = json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n"
        for split in range(1, len(frame)):
            prefix, suffix = frame[:split], frame[split:]
            with self.subTest(split=split, delivery="complete"):
                stream = ScriptedStream([lambda _: prefix, lambda _: suffix, envelope])
                with mock.patch.object(socket, "create_connection", return_value=stream) as connect:
                    with PersistentPostFiatRpcClient("127.0.0.1:9") as client:
                        first = client.call_response("account_info", request_id="first")
                        self.assertEqual(first, response)
                        self.assertFalse(stream.closed)
                        self.assertEqual(connect.call_count, 1)
                        self.assert_next_result(client)
                        self.assertEqual(connect.call_count, 1)
                        self.assertEqual([r["id"] for r in stream.sent], ["first", "next"])

            with self.subTest(split=split, delivery="truncated"):
                broken = ScriptedStream([lambda _: prefix, lambda _: b""])
                fresh = ScriptedStream([envelope])
                with mock.patch.object(socket, "create_connection", side_effect=[broken, fresh]) as connect:
                    with PersistentPostFiatRpcClient("127.0.0.1:9") as client:
                        with self.assertRaisesRegex(RpcProtocolError, "peer closed before response"):
                            client.call_response("account_info", request_id="first")
                        self.assertTrue(broken.closed)
                        self.assertEqual(connect.call_count, 1)
                        self.assertEqual([r["id"] for r in broken.sent], ["first"])
                        self.assertEqual(fresh.sent, [])
                        self.assert_next_result(client)
                        self.assertEqual(connect.call_count, 2)
                        self.assertEqual([r["id"] for r in broken.sent], ["first"])
                        self.assertEqual([r["id"] for r in fresh.sent], ["next"])

    def assert_next_result(self, client: PersistentPostFiatRpcClient) -> None:
        params = {"address": "next"}
        response = client.call_response("account_info", params, request_id="next")
        self.assertEqual(response["result"], {"method": "account_info", "params": params})
