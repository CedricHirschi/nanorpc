# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# /// script
# requires-python = ">=3.10"
# dependencies = ["protobuf"]
# ///
import errno
import pathlib
import socket
import sys

# Generated modules live in build/
sys.path.insert(0, str(pathlib.Path(__file__).parent / "build"))

import device_pb2
import nanorpc_pb2
from device import rpc_pb2


def status_name(status: int) -> str:
    # Codes outside nanorpc.Status are raw errno values of the server platform
    if status in nanorpc_pb2.Status.values():
        return nanorpc_pb2.Status.Name(status)
    return errno.errorcode.get(status, str(status))

req = rpc_pb2.DeviceRequest(id=42, stop_on_error=True)

cmd_write = req.commands.add().write_register
cmd_write.address = 0x1004
cmd_write.value = 0x1234

req.commands.add().read_register.address = 0x1008

req.commands.add().reset.code = device_pb2.HARD

print("Request:\n")
print(req)
print()

payload = req.SerializeToString()


class RPCInterface:
    def _write(self, data: bytes) -> None:
        pass

    def _read(self) -> bytes:
        pass

    def request(self, payload: bytes) -> bytes:
        self._write(payload)
        return self._read()


class TCPRPCInterface(RPCInterface):
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((self.host, self.port))

    def _write(self, data: bytes) -> None:
        self.sock.sendall(data)

    def _read(self) -> bytes:
        # The server closes the connection after one response, so read until EOF
        chunks = []
        while chunk := self.sock.recv(4096):
            chunks.append(chunk)
        return b"".join(chunks)


intf = TCPRPCInterface("localhost", 12345)
response = intf.request(payload)

res = rpc_pb2.DeviceResponse()
res.ParseFromString(response)

print(f"Response {res.id}:")
print(f"  Status: {status_name(res.status)}")
for result in res.results:
    print("  Result:")
    print(f"    Status: {status_name(result.status)}")
    result_type = result.WhichOneof("op")
    print(f"    Type: {result_type}")
    match result_type:
        case "read_register":
            print(f"    Read value: 0x{result.read_register.value:08x}")
        case "write_register":
            pass
        case "reset":
            inner = result.reset.inner
            print(f"    Reset code: {device_pb2.ResetCode.Name(inner.code)}")
            print(f"    Reset timestamp: {inner.timestamp}")
            print(f"    Reset reason: {inner.reason}")
