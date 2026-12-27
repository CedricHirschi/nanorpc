# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# /// script
# requires-python = ">=3.10"
# dependencies = ["protobuf"]
# ///
import pathlib
import sys
from xmlrpc.client import Fault, MultiCall

# Generated modules live in build/, nanorpc_xmlrpc.py in the nanorpc root
HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "build"), str(HERE.parent.parent)]

from device import rpc_pb2
from nanorpc_xmlrpc import ServerProxy

from transport import TCPRPCInterface

HARD = 2

# With an XML-RPC device: proxy = xmlrpc.client.ServerProxy("http://localhost:12345")
with ServerProxy(rpc_pb2, TCPRPCInterface("localhost", 12345)) as proxy:
    print("Methods:", proxy.system.listMethods())

    proxy.write_register(0x1004, 0x1234)
    print(f"Read value: 0x{proxy.read_register(0x1008):08x}")
    print("Reset reason:", proxy.reset(HARD)["reason"])

    # One batch
    multicall = MultiCall(proxy)
    for address in range(0x1000, 0x1010, 4):
        multicall.read_register(address)
    print("Read values:", list(multicall()))

    try:
        proxy.reset(0)
    except Fault as fault:
        print("Fault:", fault.faultCode, fault.faultString)
