# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# /// script
# requires-python = ">=3.10"
# dependencies = ["protobuf"]
# ///
import pathlib
import subprocess
import sys
import types
import unittest
from xmlrpc.client import Binary, Fault, MultiCall, ResponseError

TESTS = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS.parent), str(TESTS / "build")]

from suite import rpc_pb2

from nanorpc_xmlrpc import ServerProxy

EBUSY = 16
EINVAL = 22
EBADMSG = 74
EMSGSIZE = 90
ENOTSUP = 95
EPROTO = 71


class StdioTransport:
    """Runs the generated C server once for each request."""

    def __init__(self) -> None:
        self.requests = 0
        self.closed = False

    def request(self, payload: bytes) -> bytes:
        self.requests += 1
        return subprocess.run([TESTS / "build" / "rpc_stdio"], input=payload, stdout=subprocess.PIPE, check=True).stdout

    def close(self) -> None:
        self.closed = True


class FakeTransport:
    """Answers each request with a fixed response."""

    def __init__(self, response: bytes) -> None:
        self.response = response

    def request(self, payload: bytes) -> bytes:
        return self.response


class XMLRPCTest(unittest.TestCase):
    def setUp(self) -> None:
        self.transport = StdioTransport()
        self.proxy = ServerProxy(rpc_pb2, self.transport)

    def assertFault(self, code: int, text: str, call, *args) -> None:
        with self.assertRaises(Fault) as cm:
            call(*args)
        self.assertEqual(cm.exception.faultCode, code)
        self.assertIn(text, cm.exception.faultString)

    def test_names(self) -> None:
        self.assertEqual(self.proxy.run(5), 5)
        self.assertEqual(self.proxy.Run(6), 6)
        self.assertEqual(getattr(self.proxy, "run")(7), 7)

    def test_single_and_no_value(self) -> None:
        self.assertEqual(self.proxy.echo("hello", "note"), "hello")
        self.assertIsNone(self.proxy.ping())

    def test_all_types(self) -> None:
        result = self.proxy.convert(
            0xFFFFFFFF, "text", True, 1.5, "GREEN", b"\x00\xff", {"data": Binary(b"in")}, [{"data": b"a"}, {}], (1, -2)
        )
        self.assertEqual(result, {
            "number": 0xFFFFFFFF,
            "text": "text",
            "flag": True,
            "real": 1.5,
            "color": 1,
            "data": Binary(b"\x00\xff"),
            "item": {"data": Binary(b"in")},
            "items": [{"data": Binary(b"a")}, {"data": Binary(b"")}],
            "numbers": [1, -2],
        })
        self.assertIsInstance(result["data"], Binary)

    def test_missing_message(self) -> None:
        self.assertIsNone(self.proxy.convert(0, "", False, 0, 0, b"", {}, [], [])["item"])

    def test_device_errors(self) -> None:
        with self.assertRaises(Fault) as cm:
            self.proxy.run(-EBUSY)
        self.assertEqual((cm.exception.faultCode, cm.exception.faultString), (EBUSY, "EBUSY"))
        self.assertFault(ENOTSUP, "ENOTSUP", self.proxy.missing, 1)

    def test_bad_calls_are_not_sent(self) -> None:
        self.assertFault(ENOTSUP, "nope", self.proxy.nope, 1)
        self.assertFault(ENOTSUP, "system.nope", self.proxy.system.nope)
        self.assertFault(EINVAL, "takes 1 arguments (value), got 0", self.proxy.run)
        self.assertFault(EINVAL, "got 2", self.proxy.run, 1, 2)
        self.assertFault(EINVAL, "None", self.proxy.run, None)
        self.assertFault(EINVAL, "run: ", self.proxy.run, "1")
        self.assertFault(EINVAL, "range", self.proxy.run, 2**31)
        self.assertFault(EINVAL, "None", self.proxy.convert, 0, "", False, 0, 0, b"", {"data": None}, [], [])
        self.assertFault(EINVAL, "nope", self.proxy.convert, 0, "", False, 0, 0, b"", {"nope": 1}, [], [])
        self.assertEqual(self.transport.requests, 0)

    def test_multicall(self) -> None:
        multicall = MultiCall(self.proxy)
        multicall.run(1)
        multicall.run(-EBUSY)
        multicall.nope()
        multicall.ping()
        multicall.Run(2)
        results = multicall()

        self.assertEqual(self.transport.requests, 1)
        self.assertEqual(results[0], 1)
        self.assertFault(EBUSY, "EBUSY", lambda: results[1])
        self.assertFault(ENOTSUP, "nope", lambda: results[2])
        self.assertIsNone(results[3])
        self.assertEqual(results[4], 2)

    def test_multicall_sizes(self) -> None:
        self.assertEqual(list(MultiCall(self.proxy)()), [])
        self.assertEqual(self.transport.requests, 0)

        multicall = MultiCall(self.proxy)
        for i in range(10):  # The default --max-count
            multicall.run(i)
        self.assertEqual(list(multicall()), list(range(10)))

        multicall.run(10)
        self.assertFault(EBADMSG, "EBADMSG", multicall)

    def test_list_methods(self) -> None:
        self.assertEqual(
            self.proxy.system.listMethods(),
            ["convert", "echo", "missing", "ping", "run", "system.listMethods", "system.multicall"],
        )
        self.assertEqual(self.transport.requests, 0)

    def test_close(self) -> None:
        with self.proxy as proxy:
            self.assertIs(proxy("transport"), self.transport)
            self.assertFalse(self.transport.closed)
        self.assertTrue(self.transport.closed)

        self.transport.closed = False
        self.proxy("close")()
        self.assertTrue(self.transport.closed)

        ServerProxy(rpc_pb2, FakeTransport(b""))("close")()  # A transport without close()

    def test_bad_responses(self) -> None:
        def response(**kwargs) -> bytes:
            return rpc_pb2.SuiteResponse(**kwargs).SerializeToString()

        ok = {"run": {"value": 1}}
        self.assertEqual(ServerProxy(rpc_pb2, FakeTransport(response(id=1, results=[ok]))).run(1), 1)
        for name, payload in {
            "not protobuf": b"\xff",
            "empty": b"",
            "other id": response(id=2, results=[ok]),
            "other id with an error": response(id=2, status="EBUSY", results=[{"status": "EBUSY"}]),
            "too few results": response(id=1),
            "too many results": response(id=1, results=[ok, ok]),
            "other method": response(id=1, results=[{"ping": {}}]),
        }.items():
            with self.subTest(name), self.assertRaises(ResponseError):
                ServerProxy(rpc_pb2, FakeTransport(payload)).run(1)

        proxy = ServerProxy(rpc_pb2, FakeTransport(response(id=1, status="EMSGSIZE")))
        self.assertFault(EMSGSIZE, "EMSGSIZE", proxy.run, 1)

    def test_ids_change(self) -> None:
        proxy = ServerProxy(rpc_pb2, FakeTransport(rpc_pb2.SuiteResponse(id=1, results=[{"run": {}}]).SerializeToString()))
        proxy.run(1)
        with self.assertRaises(ResponseError):  # The old response again
            proxy.run(1)

    def test_other_schema(self) -> None:
        def request(payload: bytes) -> bytes:
            other = rpc_pb2.SuiteRequest.FromString(payload)
            other.schema ^= 1
            return self.transport.request(other.SerializeToString())

        proxy = ServerProxy(rpc_pb2, types.SimpleNamespace(request=request))
        self.assertFault(EPROTO, "different protos", proxy.run, 1)

    def test_transport_errors_pass_through(self) -> None:
        def request(payload: bytes) -> bytes:
            raise ConnectionRefusedError

        with self.assertRaises(ConnectionRefusedError):
            ServerProxy(rpc_pb2, types.SimpleNamespace(request=request)).run(1)

    def test_service(self) -> None:
        self.assertEqual(ServerProxy(rpc_pb2, self.transport, service="Suite").run(1), 1)
        with self.assertRaisesRegex(ValueError, "Suite"):
            ServerProxy(rpc_pb2, self.transport, service="Nope")


if __name__ == "__main__":
    unittest.main()
