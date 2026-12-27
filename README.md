<!--
SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>

SPDX-License-Identifier: Zlib
-->

# nanorpc

nanorpc turns a proto3 `service` into a batched request/response RPC for
microcontrollers. The server side is C on top of [nanopb](https://github.com/nanopb/nanopb),
with all storage statically allocated. The client side can be any language with
protobuf support; the example uses Python. nanorpc does not care about the
transport: the generated `handle()` function takes request bytes and writes
response bytes, so UART, USB, TCP or anything else works.

## How it works

Write an ordinary service:

```proto
syntax = "proto3";

package device;

service Device {
  rpc ReadRegister (ReadRegisterRequest)   returns (ReadRegisterResponse);
  rpc WriteRegister(WriteRegisterRequest)  returns (WriteRegisterResponse);
  rpc Reset(ResetRequest)                  returns (ResetResponse);
}
```

`nanorpc.py device.proto` generates:

| File | Contents |
| --- | --- |
| `device.rpc.proto` | Wire messages for each service (below) |
| `device.rpc.options` | nanopb `max_count` for the command and result lists |
| `device.rpc.server.h/.c` | Handler table, workspace and `handle()` function |

Each service `X` becomes one request that carries a batch of commands, and one
response with a result for each command:

```proto
message DeviceCommand {
  oneof op {
    .device.ReadRegisterRequest read_register = 2;
    .device.WriteRegisterRequest write_register = 3;
    .device.ResetRequest reset = 4;
  }
}

message DeviceRequest {
  enum Schema {
    MISSING = 0;
    CURRENT = 1793626714; // Fingerprint of the service
  }

  uint32 id = 1;
  bool stop_on_error = 2;
  Schema schema = 3;
  repeated DeviceCommand commands = 4;
}

message DeviceResult {
  .nanorpc.Status status = 1;
  oneof op { /* the matching responses */ }
}

message DeviceResponse {
  uint32 id = 1;
  bool stop_on_error = 2;
  .nanorpc.Status status = 3;
  repeated DeviceResult results = 4;
}
```

Batch rules:

- Commands run in order. The response echoes `id` and has one result for each command.
- A failing command gets its error code in its `status` and no payload.
- With `stop_on_error` set, the commands after the first failure are skipped and get `ECANCELED`.
- The response `status` is the first error in the batch, or `OK`. An empty batch returns `EINVAL`.
- `schema` must be `CURRENT`, or the server answers `EPROTO` and runs nothing. This
  protects a device from clients that were generated from another version of the proto.
- If the request can't be decoded (`EBADMSG`) or the response doesn't fit in the
  buffer (`EMSGSIZE`), the server sends a response that carries only a status.
  With `EMSGSIZE` the commands have already run, so don't blindly retry.

Status codes (`nanorpc.Status` in `nanorpc.proto`) use Linux errno numbers. The
server converts errno codes to these by name, so the values are the same on
platforms with different numbering, such as newlib. Codes not in the enum are
sent as `EIO`.

## Quick start

```sh
git clone --recursive https://github.com/CedricHirschi/nanorpc.git    # or: git submodule update --init
cd nanorpc/examples/device
make run
```

This needs `make`, `gcc` and [uv](https://docs.astral.sh/uv/). uv provides
`protobuf` and `grpcio-tools`, so you don't need to install them. `make run`
builds a TCP server on port 12345 and runs the Python client against it:

```
Response 42:
  Status: OK
  Result:
    Status: OK
    Type: write_register
  Result:
    Status: OK
    Type: read_register
    Read value: 0x00000008
  Result:
    Status: OK
    Type: reset
    Reset code: HARD
    ...
```

## Using it in your project

### With make

Include `nanorpc.mk`. It works out its own location and includes nanopb's
`extra/nanopb.mk`, so you don't need to set any paths:

```make
BUILD = build

NANORPC_PROTOS = device         # services in the current directory, without .proto
NANORPC_BUILD = $(BUILD)
include path/to/nanorpc/nanorpc.mk

SERVER_SRC = server.c device.c $(NANORPC_CORE) $(NANORPC_GEN_C)

all: $(BUILD)/server $(NANORPC_GEN_PY)

$(BUILD)/server: $(SERVER_SRC) $(NANORPC_DIR)/nanorpc.h $(NANORPC_GEN_H)
	gcc -o $@ $(SERVER_SRC) -I. $(NANORPC_INC)
```

| Variable | |
| --- | --- |
| `NANORPC_PROTOS` | In: service protos to generate, and the protos they import. Set before `include`. |
| `NANORPC_BUILD` | In: output directory, default `build`. Set before `include`. |
| `NANORPC_CORE` | Out: `nanorpc.c` and the nanopb core sources |
| `NANORPC_GEN_C` / `NANORPC_GEN_H` | Out: generated C sources and headers |
| `NANORPC_GEN_PY` | Out: generated Python modules (optional) |
| `NANORPC_INC` | Out: compiler include flags |
| `NANORPC_DIR` / `NANOPB_DIR` | nanorpc and nanopb paths. Set `NANOPB_DIR` to use your own nanopb. |
| `NANORPC_GEN`, `NANORPC_NANOPB_GEN`, `NANORPC_PROTOC_PY` | Generator commands. Override them to use tools you already have instead of `uv run`. |

`nanorpc.mk` only defines rules for generated files. It leaves `all`, `clean`
and your other targets to you.

### With CMake

Add nanorpc with `add_subdirectory()` or `FetchContent`, then link the generated
library. This needs CMake 3.16 or newer and a project with C enabled:

```cmake
add_subdirectory(path/to/nanorpc)

nanorpc_add_library(device_rpc device.proto)

add_executable(server server.c device.c)
target_link_libraries(server PRIVATE device_rpc)
```

`nanorpc_add_library(<target> <proto>... [MAX_COUNT <n>] [PYTHON])` takes the
service protos and the protos they import, from any folder. All output lands flat
in `${CMAKE_CURRENT_BINARY_DIR}/<target>`, so protos import each other by file name.

| Option | |
| --- | --- |
| `MAX_COUNT <n>` | Maximum number of commands per batch (default: 10) |
| `PYTHON` | Also generate the Python modules |

Set these before adding nanorpc to change the defaults:

| Variable | |
| --- | --- |
| `NANOPB_DIR` | Absolute path to your own nanopb |
| `NANORPC_GEN`, `NANORPC_NANOPB_GEN`, `NANORPC_PROTOC_PY` | Generator commands as CMake lists, to use tools you already have instead of `uv run` |

nanopb options such as `PB_FIELD_32BIT` go on the `nanorpc` target:
`target_compile_definitions(nanorpc PUBLIC PB_FIELD_32BIT)`.

The example builds with CMake too:

```sh
cd nanorpc/examples/device
cmake -S . -B build/cmake && cmake --build build/cmake
build/cmake/server &
PYTHONPATH=build/cmake/device_rpc uv run client.py
```

### Without make or CMake

Proto files are named relative to the include paths `-I<build> -I<nanorpc> -I.`,
so all output ends up flat in `<build>`:

```sh
uv run nanorpc/nanorpc.py device.proto -o build
for p in nanorpc.proto device.proto device.rpc.proto; do
  uv run --with=protobuf --with=grpcio-tools nanorpc/nanopb/generator/nanopb_generator.py \
    -Ibuild -Inanorpc -I. -D build $p
done
```

Then compile `nanorpc.c`, the nanopb core (`pb_common.c`, `pb_encode.c`,
`pb_decode.c`) and the generated `.c` files, with `nanorpc/`, `nanopb/` and
`build/` on the include path.

## Server (C)

Write one handler per method. A handler returns `0` or `-errno`, and a `NULL`
handler answers `ENOTSUP`. Pass the handler table, a workspace and the buffers
to `handle()`:

```c
#include "device.rpc.server.h"

static int read_register(void *ctx, const device_ReadRegisterRequest *req,
                         device_ReadRegisterResponse *res) {
  return device_read_register(req->address, &res->value);
}

static const device_rpc_Device_ops ops = {
    .read_register = read_register,
    // ...
};

// Request and response storage, static to keep it off the stack
static device_rpc_Device_workspace ws;

uint8_t rx[device_rpc_DeviceRequest_size];
uint8_t tx[1024];
size_t tx_len;

// rx_len bytes received from the transport
if (device_rpc_Device_handle(&ops, ctx, &ws, rx, rx_len, tx, sizeof(tx), &tx_len) == 0) {
  // send tx_len bytes from tx
}
```

`handle()` returns `0` whenever `tx` holds a response to send, including
responses for failed requests. It returns `-EMSGSIZE` only if not even a
status-only response fits. `ctx` is passed through to every handler.

`rx` must hold exactly one whole request. If your transport can split or join
messages (UART, TCP), add framing: a cut-off request can still decode, and then
only part of its commands run.

For string fields in responses without a nanopb `max_size`, set
`.funcs.encode = nanorpc_encode_string` and `.arg` to the string (see
`examples/device/server.c`). The string is read after all commands have run, so
it must stay valid and unchanged until `handle()` returns.

String and bytes fields in requests need a `max_size` in your `.options` file
(`device.options`), and repeated fields a `max_count`. Otherwise their content would
be dropped, so the generated server doesn't compile and names the message. Requests
can't contain messages that contain themselves, for the same reason.

The alternative is nanopb's `callback_function` message option, together with
`-DNANORPC_ALLOW_UNBOUNDED_REQUESTS` to turn that error off. The whole batch is
decoded before the first handler runs, so such a callback has to store the data of
every command. Setting `.funcs.decode` has no effect, as the request is cleared before
decoding.

## Client (Python)

protoc places `device.rpc.proto` at `device/rpc_pb2.py`, so you import it as a
submodule:

```python
import device_pb2
from device import rpc_pb2

req = rpc_pb2.DeviceRequest(id=42, stop_on_error=True, schema=rpc_pb2.DeviceRequest.CURRENT)
req.commands.add().read_register.address = 0x1008
req.commands.add().reset.code = device_pb2.HARD

response = transport.request(req.SerializeToString())

res = rpc_pb2.DeviceResponse()
res.ParseFromString(response)
for result in res.results:
    print(result.status, result.WhichOneof("op"))
```

### In place of XML-RPC

`nanorpc_xmlrpc.py` lets scripts written for `xmlrpc.client.ServerProxy` talk to
nanorpc devices. Only the line that creates the proxy changes:

```python
from device import rpc_pb2
from nanorpc_xmlrpc import ServerProxy

# proxy = xmlrpc.client.ServerProxy("http://192.168.1.5:8080")
proxy = ServerProxy(rpc_pb2, transport)

proxy.write_register(0x1004, 0x1234)
value = proxy.read_register(0x1008)
```

`transport` is any object with `request(payload: bytes) -> bytes`. The file needs
only `protobuf`; put it and the generated modules on the Python path. If the proto
has several services, pick one with `service="Device"`.

- **Names:** `read_register` and `ReadRegister` both work.
- **Arguments** are positional, in the order the fields are written in the
  `.proto`. All of them are required. Dicts fill nested messages, lists fill
  repeated fields, and enums take a number or a name.
- **Results:** no fields return `None`, one field returns its value, several
  return a dict. Nested messages are dicts, enums are numbers and `bytes` are
  `xmlrpc.client.Binary`.
- **Errors** raise `xmlrpc.client.Fault` with the `nanorpc.Status` number and
  name, such as `Fault(16, "EBUSY")`. Unknown methods (`ENOTSUP`) and bad arguments
  (`EINVAL`) are not sent. A response that doesn't fit the request raises
  `xmlrpc.client.ResponseError`.
- **`xmlrpc.client.MultiCall`** works and sends all calls as one batch. A batch
  larger than `--max-count` raises `Fault` with `EBADMSG`, and none of it runs.
- A device generated from another version of the proto raises `Fault` with `EPROTO`.
- `system.listMethods()`, `with` blocks and `proxy("close")()` work too.

`make run CLIENT=client_xmlrpc.py` in `examples/device` runs an example.

XML-RPC integers are signed, so scripts may pass `-1` for `0xFFFFFFFF`. `uint32`
fields reject negative numbers with `EINVAL`.

## Generator options

```
uv run nanorpc.py <src.proto> [-o DIR] [-I DIR]... [-c] [-m N]
```

| Option | |
| --- | --- |
| `-o, --output DIR` | Output directory (default: next to the source file) |
| `-I, --include DIR` | Additional include path for imported protos, can be repeated |
| `-c, --no-c` | Don't generate the C server files |
| `-m, --max-count N` | Maximum number of commands per batch (default: 10) |

## Limitations

- Only proto3 syntax is supported.
- Client and server must be generated from the same proto. Any change to the methods,
  messages or enums of a service changes its `schema`, and the server rejects clients
  with another one. Comments and options can differ.
- Streaming methods aren't supported.
- Every service needs at least one method.
- Method names must not become C keywords in snake_case, such as `Register` or `Switch`.
- A batch holds at most `--max-count` commands.
- Importing `google/protobuf/*.proto` isn't supported.
- With `nanorpc.mk`, the protos listed in `NANORPC_PROTOS` must be in the current directory.

## Tests

```sh
make -C tests
```

This needs `make`, `gcc` with the address and undefined behavior sanitizers, and
uv. The C tests run twice, the second time with `-fshort-enums` as on bare-metal ARM.
The CMake test is skipped if `cmake` is not installed.

`make -C tests arm` compiles the C code for Cortex-M0 and M4 with
`arm-none-eabi-gcc`. GitHub runs all of this for pull requests and `main`.

## Layout

| Path | |
| --- | --- |
| `nanorpc.py` | Generator |
| `nanorpc.c`, `nanorpc.h` | C runtime: batching, status mapping, encode/decode helpers |
| `nanorpc.proto` | Shared `Status` enum |
| `nanorpc_xmlrpc.py` | Python client that works like `xmlrpc.client.ServerProxy` |
| `nanorpc.mk` | Include file for Makefiles |
| `CMakeLists.txt` | CMake support |
| `nanopb/` | nanopb (git submodule) |
| `examples/device/` | TCP server in C and Python clients |
| `tests/` | Tests for the C code, the generator, the XML-RPC style client, `nanorpc.mk` and CMake |
| `LICENSE`, `LICENSES/` | License texts |

## License

nanorpc is licensed under the [zlib license](LICENSE), the same license as nanopb.

Code generated by `nanorpc.py` (`*.rpc.proto`, `*.rpc.options`,
`*.rpc.server.h/.c`) is not covered by that license. It is licensed under
0BSD, so you can use it under any terms without attribution.

Every file carries [SPDX](https://spdx.dev/) headers, and you can check them with
[REUSE](https://reuse.software/): `uvx reuse lint`.
<!-- REUSE-IgnoreStart -->
Generated files carry `SPDX-License-Identifier: 0BSD`. If you commit them to a
REUSE-compliant repository, add `LICENSES/0BSD.txt` there.
<!-- REUSE-IgnoreEnd -->
