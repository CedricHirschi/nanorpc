# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

"""Calls nanorpc services like xmlrpc.client.ServerProxy calls XML-RPC servers.

    from device import rpc_pb2
    from nanorpc_xmlrpc import ServerProxy

    proxy = ServerProxy(rpc_pb2, transport)
    value = proxy.read_register(0x1008)

transport is any object with request(payload: bytes) -> bytes. Errors raise
xmlrpc.client.Fault, and xmlrpc.client.MultiCall sends its calls as one batch.
"""

from collections.abc import MutableMapping, MutableSequence
from xmlrpc.client import Binary, Fault, ResponseError

from google.protobuf.message import DecodeError, Message


def _to_proto(value):
    if value is None:
        raise TypeError("None is not supported")
    if isinstance(value, Binary):
        return value.data
    if isinstance(value, dict):
        return {k: _to_proto(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_proto(v) for v in value]
    return value


def _from_proto(value):
    if isinstance(value, Message):
        return {
            f.name: None if f.has_presence and not value.HasField(f.name) else _from_proto(getattr(value, f.name))
            for f in value.DESCRIPTOR.fields
        }
    if isinstance(value, MutableMapping):
        return {k: _from_proto(v) for k, v in value.items()}
    if isinstance(value, MutableSequence):
        return [_from_proto(v) for v in value]
    if isinstance(value, bytes):
        return Binary(value)
    return value


class _Method:
    def __init__(self, send, name):
        self._send = send
        self._name = name

    def __getattr__(self, name):
        return _Method(self._send, f"{self._name}.{name}")

    def __call__(self, *args):
        return self._send(self._name, args)


class ServerProxy:
    def __init__(self, rpc_module, transport, service=None):
        """service is only needed if the proto has more than one."""
        file = rpc_module.DESCRIPTOR
        services = {name: s for dep in file.dependencies for name, s in dep.services_by_name.items() if f"{name}Request" in file.message_types_by_name}
        if service is None and len(services) == 1:
            service = next(iter(services))
        if service not in services:
            raise ValueError(f"service must be one of {', '.join(services)}")

        self.__service = service
        self.__transport = transport
        self.__id = 0
        self.__request_type = getattr(rpc_module, f"{service}Request")
        self.__response_type = getattr(rpc_module, f"{service}Response")
        self.__command_type = getattr(rpc_module, f"{service}Command")
        self.__status = self.__response_type.DESCRIPTOR.fields_by_name["status"].enum_type

        # The generator writes one command field per method, in the same order
        self.__commands = {}
        self.__names = {}
        for method, field in zip(services[service].methods, self.__command_type.DESCRIPTOR.fields):
            self.__commands[field.name] = field.message_type
            self.__names[method.name] = self.__names[field.name] = field.name

    def __fault(self, status, reason=None):
        if isinstance(status, str):
            status = self.__status.values_by_name[status].number
        value = self.__status.values_by_number.get(status)
        name = value.name if value else str(status)
        return Fault(status, f"{name}: {reason}" if reason else name)

    def __command(self, method, params):
        name = self.__names.get(method)
        if name is None:
            raise self.__fault("ENOTSUP", f"unknown method {method}")

        fields = self.__commands[name].fields
        if len(params) != len(fields):
            raise self.__fault("EINVAL", f"{method} takes {len(fields)} arguments ({', '.join(f.name for f in fields)}), got {len(params)}")

        try:
            return self.__command_type(**{name: {f.name: _to_proto(p) for f, p in zip(fields, params)}})
        except (TypeError, ValueError) as e:
            raise self.__fault("EINVAL", f"{method}: {e}") from e

    def __send(self, commands):
        """Sends one batch and returns a value or a Fault for each command."""
        self.__id = self.__id % 0xFFFFFFFF + 1
        request = self.__request_type(id=self.__id, schema=self.__request_type.CURRENT, commands=commands)
        try:
            response = self.__response_type.FromString(self.__transport.request(request.SerializeToString()))
        except DecodeError as e:
            raise ResponseError(f"cannot decode the response: {e}") from e

        # A request the server can't decode is answered without its id
        if response.id != self.__id and (response.id != 0 or response.status == 0):
            raise ResponseError(f"expected response {self.__id}, got {response.id}")
        if response.status != 0 and not response.results:
            mismatch = response.status == self.__status.values_by_name["EPROTO"].number
            raise self.__fault(response.status, "client and device were generated from different protos" if mismatch else None)
        if len(response.results) != len(commands):
            raise ResponseError(f"expected {len(commands)} results, got {len(response.results)}")
        return [self.__result(c.WhichOneof("op"), r) for c, r in zip(commands, response.results)]

    def __result(self, name, result):
        if result.status != 0:
            return self.__fault(result.status)
        if result.WhichOneof("op") != name:
            raise ResponseError(f"expected a result for {name}, got {result.WhichOneof('op')}")
        values = _from_proto(getattr(result, name))
        if len(values) > 1:
            return values
        return next(iter(values.values()), None)

    def __multicall(self, calls):
        results = []
        for call in calls:
            try:
                results.append(self.__command(call["methodName"], call["params"]))
            except Fault as fault:
                results.append(fault)

        commands = [r for r in results if not isinstance(r, Fault)]
        answers = iter(self.__send(commands) if commands else [])
        results = [r if isinstance(r, Fault) else next(answers) for r in results]

        # The format xmlrpc.client.MultiCall expects
        return [{"faultCode": r.faultCode, "faultString": r.faultString} if isinstance(r, Fault) else [r] for r in results]

    def __request(self, method, params):
        if method == "system.multicall" and len(params) == 1:
            return self.__multicall(*params)
        if method == "system.listMethods" and not params:
            return sorted([*self.__commands, "system.listMethods", "system.multicall"])

        result = self.__send([self.__command(method, params)])[0]
        if isinstance(result, Fault):
            raise result
        return result

    def __close(self):
        close = getattr(self.__transport, "close", None)
        if close:
            close()

    def __getattr__(self, name):
        return _Method(self.__request, name)

    def __call__(self, attr):
        if attr == "close":
            return self.__close
        if attr == "transport":
            return self.__transport
        raise AttributeError(f"Attribute {attr!r} not found")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.__close()

    def __repr__(self):
        return f"<ServerProxy for {self.__service}>"
