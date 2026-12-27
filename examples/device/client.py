# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# /// script
# requires-python = ">=3.10"
# dependencies = ["protobuf"]
# ///
import pathlib
import sys

# Generated modules live in build/
sys.path.insert(0, str(pathlib.Path(__file__).parent / "build"))

import device_pb2
import nanorpc_pb2
from device import rpc_pb2

from transport import RPCInterface, TCPRPCInterface

req = rpc_pb2.DeviceRequest(id=42, stop_on_error=True, schema=rpc_pb2.DeviceRequest.CURRENT)

cmd_write = req.commands.add().write_register
cmd_write.address = 0x1004
cmd_write.value = 0x1234

req.commands.add().read_register.address = 0x1008

req.commands.add().reset.code = device_pb2.HARD

print("Request:\n")
print(req)
print()

payload = req.SerializeToString()

intf: RPCInterface = TCPRPCInterface("localhost", 12345)
response = intf.request(payload)

res = rpc_pb2.DeviceResponse()
res.ParseFromString(response)

print(f"Response {res.id}:")
print(f"  Status: {nanorpc_pb2.Status.Name(res.status)}")
for result in res.results:
    print("  Result:")
    print(f"    Status: {nanorpc_pb2.Status.Name(result.status)}")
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

if res.status != nanorpc_pb2.OK:
    sys.exit(1)
