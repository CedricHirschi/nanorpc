# SPDX-FileCopyrightText: 2026 Cedric Hirschi <cedr02@live.com>
#
# SPDX-License-Identifier: Zlib

# /// script
# requires-python = ">=3.10"
# dependencies = ["grpcio-tools", "protobuf"]
# ///
import pathlib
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


class MakeTest(TempDirTest):
    def make(self, *args: str) -> None:
        result = self.run_in_dir("make", *args)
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

        self.make()
        self.assertIn("char note[8];", header.read_text())
        self.make("-q")  # Fails if anything is left to do

        with self.subTest("Python modules import"):
            code = "from suite import rpc_pb2; rpc_pb2.SuiteRequest().commands.add().run.value = 1"
            result = subprocess.run([sys.executable, "-c", code], cwd=self.dir / "build", capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

        with self.subTest("Changed options rebuild"):
            (self.dir / "suite.options").write_text("suite.EchoRequest.note max_size:9\n")
            self.make()
            self.assertIn("char note[9];", header.read_text())


if __name__ == "__main__":
    unittest.main()
