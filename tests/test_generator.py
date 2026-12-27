# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# /// script
# requires-python = ">=3.10"
# dependencies = ["grpcio-tools", "protobuf"]
# ///
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = pathlib.Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT))

import nanorpc

MESSAGE = "message M { uint32 a = 1; }\n"


class TempDirTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)

    def run_in_dir(self, *cmd: str) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, cwd=self.dir, capture_output=True, text=True)


class GeneratorTest(TempDirTest):
    def generate(self, proto: str, *args: str) -> subprocess.CompletedProcess:
        (self.dir / "svc.proto").write_text(proto)
        return self.run_in_dir(sys.executable, str(ROOT / "nanorpc.py"), "svc.proto", *args)

    def test_camel_to_snake(self) -> None:
        for name, expected in {
            "Reset": "reset",
            "ReadRegister": "read_register",
            "GetHTTPStatus": "get_http_status",
            "Read2Bytes": "read2_bytes",
            "already_snake": "already_snake",
        }.items():
            self.assertEqual(nanorpc.camel_to_snake(name), expected)

    def test_rejected(self) -> None:
        for proto, error in [
            ('syntax = "proto2"; message M {} service S { rpc A(M) returns (M); }', "Only proto3"),
            ('syntax = "proto3";' + MESSAGE + "service S { rpc A(stream M) returns (M); }", "Streaming"),
            ('syntax = "proto3";' + MESSAGE + "service S { rpc A(M) returns (stream M); }", "Streaming"),
            ('syntax = "proto3"; service S {}', "no methods"),
        ]:
            with self.subTest(proto=proto):
                result = self.generate(proto)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertFalse((self.dir / "svc.rpc.proto").exists())

    def test_include_path(self) -> None:
        (self.dir / "inc").mkdir()
        (self.dir / "inc" / "types.proto").write_text('syntax = "proto3"; package types;' + MESSAGE)
        proto = 'syntax = "proto3"; import "types.proto"; service S { rpc A(types.M) returns (types.M); }'

        result = self.generate(proto)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("types.proto: File not found", result.stderr)

        result = self.generate(proto, "-I", "inc")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('import "types.proto";', (self.dir / "svc.rpc.proto").read_text())


    def test_fingerprint(self) -> None:
        types = """syntax = "proto3"; package types;
            enum Mode { OFF = 0; ON = 1; }
            message Inner { uint32 address = 1; uint32 value = 2; Inner next = 3; }"""
        proto = """syntax = "proto3"; import "types.proto";
            message Q { types.Inner inner = 1; types.Mode mode = 2; }
            message R { uint32 a = 1; }
            service S { rpc A(Q) returns (R); rpc B(Q) returns (R); }"""

        def fingerprint(types: str, proto: str) -> str:
            (self.dir / "types.proto").write_text(types)
            result = self.generate(proto)
            self.assertEqual(result.returncode, 0, result.stderr)
            return re.search(r"CURRENT = (\d+);", (self.dir / "svc.rpc.proto").read_text())[1]

        base = fingerprint(types, proto)
        with self.subTest("Unrelated changes"):
            self.assertEqual(fingerprint(types + "// Comment\nmessage Unused {}", proto), base)
            self.assertEqual(fingerprint(types, proto.replace("uint32 a = 1", "uint32 a = 1 [deprecated = true]")), base)

        changed = {
            "method inserted": (types, proto.replace("rpc A", "rpc C(Q) returns (R); rpc A")),
            "methods swapped": (types, proto.replace("rpc A", "rpc X").replace("rpc B", "rpc A").replace("rpc X", "rpc B")),
            "field type": (types, proto.replace("uint32 a", "sint32 a")),
            "field repeated": (types, proto.replace("uint32 a", "repeated uint32 a")),
            "imported field number": (types.replace("value = 2", "value = 4"), proto),
            "imported fields swapped": (types.replace("address = 1", "value = 1").replace("value = 2", "address = 2"), proto),
            "imported enum value": (types.replace("ON = 1", "ON = 2"), proto),
        }
        for name, protos in changed.items():
            with self.subTest(name):
                self.assertNotEqual(fingerprint(*protos), base)


class BuildTest(TempDirTest):
    def check(self, *cmd: str) -> None:
        result = self.run_in_dir(*cmd)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def check_python(self, path: pathlib.Path) -> None:
        code = "from suite import rpc_pb2; rpc_pb2.SuiteRequest().commands.add().run.value = 1"
        result = subprocess.run([sys.executable, "-c", code], cwd=path, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_make(self) -> None:
        for name in ["suite.proto", "suite.options", "common.proto"]:
            shutil.copy(TESTS / name, self.dir)
        (self.dir / "Makefile").write_text(
            "NANORPC_PROTOS = suite common\n"
            f"include {ROOT}/nanorpc.mk\n"
            "all: $(NANORPC_GEN_C) $(NANORPC_GEN_H) $(NANORPC_GEN_PY)\n"
        )
        header = self.dir / "build" / "suite.pb.h"

        self.check("make")
        self.assertIn("char note[8];", header.read_text())
        self.check("make", "-q")  # Fails if anything is left to do

        with self.subTest("Python modules import"):
            self.check_python(self.dir / "build")

        with self.subTest("Changed options rebuild"):
            (self.dir / "suite.options").write_text("suite.EchoRequest.note max_size:9\n")
            self.check("make")
            self.assertIn("char note[9];", header.read_text())

    def test_unbounded_requests(self) -> None:
        (self.dir / "svc.proto").write_text("""syntax = "proto3"; package svc;
            message Text { uint32 a = 1; string text = 2; }
            message Data { bytes data = 1; }
            message List { repeated uint32 list = 1; }
            message Nested { Data inner = 1; }
            message Recursive { Recursive next = 1; }
            message Loop { Recursive start = 1; }
            message Bounded { string text = 1; repeated uint32 list = 2; }
            message Response { string text = 1; }
            service S {
              rpc A(Text) returns (Response);
              rpc B(Data) returns (Response);
              rpc C(List) returns (Response);
              rpc D(Nested) returns (Response);
              rpc E(Loop) returns (Response);
              rpc F(Bounded) returns (Response);
            }""")
        (self.dir / "svc.options").write_text("svc.Bounded.text max_size:8\nsvc.Bounded.list max_count:4\n")
        (self.dir / "Makefile").write_text(
            "NANORPC_PROTOS = svc\n"
            f"include {ROOT}/nanorpc.mk\n"
            "server.o: $(NANORPC_GEN_C) $(NANORPC_GEN_H)\n"
            "\tgcc $(CFLAGS) -c build/svc.rpc.server.c -o $@ $(NANORPC_INC)\n"
        )

        result = self.run_in_dir("make", "server.o")
        self.assertNotEqual(result.returncode, 0)
        for error in ["svc.Text", "svc.Data", "svc.List", "svc.Nested"]:
            self.assertIn(f"{error} needs max_size or max_count", result.stderr)
        for fields in ["check: text\"", "check: data\"", "check: list\"", "check: inner.data\""]:
            self.assertIn(fields, result.stderr)
        self.assertRegex(result.stderr, "svc.Loop contains itself.*check: start.next")
        self.assertNotIn("svc.Bounded needs", result.stderr)
        self.assertNotIn("svc.Response needs", result.stderr)

        self.check("make", "server.o", "CFLAGS=-DNANORPC_ALLOW_UNBOUNDED_REQUESTS")

    @unittest.skipUnless(shutil.which("cmake"), "cmake is not installed")
    def test_cmake(self) -> None:
        # Protos in another folder than the CMakeLists.txt
        (self.dir / "proto").mkdir()
        for name in ["suite.proto", "suite.options", "common.proto"]:
            shutil.copy(TESTS / name, self.dir / "proto")
        shutil.copy(TESTS / "test_server.c", self.dir)
        (self.dir / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.16)\n"
            "project(test C)\n"
            f'add_subdirectory("{ROOT}" nanorpc)\n'
            "nanorpc_add_library(suite_rpc proto/suite.proto proto/common.proto MAX_COUNT 4 PYTHON)\n"
            "add_executable(test_server test_server.c)\n"
            "target_link_libraries(test_server PRIVATE suite_rpc)\n"
        )
        out = self.dir / "build" / "suite_rpc"

        self.check("cmake", "-S", ".", "-B", "build", "-DCMAKE_C_FLAGS=-Wall -Wextra -Werror")
        self.check("cmake", "--build", "build")
        self.check("build/test_server")
        self.assertIn("char note[8];", (out / "suite.pb.h").read_text())
        self.assertIn("max_count:4", (out / "suite.rpc.options").read_text())

        with self.subTest("Python modules import"):
            self.check_python(out)

        with self.subTest("Changed options rebuild"):
            (self.dir / "proto" / "suite.options").write_text("suite.EchoRequest.note max_size:9\n")
            self.check("cmake", "--build", "build")
            self.assertIn("char note[9];", (out / "suite.pb.h").read_text())


if __name__ == "__main__":
    unittest.main()
