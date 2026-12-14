"""Offline CLI contract for the operation-schema generator."""

import importlib.util
import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/generate_operation_schemas.py"
SPEC = importlib.util.spec_from_file_location("generate_operation_schemas", SCRIPT)
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)
SCHEMA = {"operations": {"demo": "Demo"}, "structs": {"Demo": {"z": "str", "a": "bool"}}}
GENERATED = ('{\n "operations": {\n  "demo": "Demo"\n },\n "structs": {\n'
             '  "Demo": {\n   "z": "str",\n   "a": "bool"\n  }\n }\n}\n')


class OperationSchemaCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "schemas.json"
        self.path.write_bytes(GENERATED.encode())
        self.output = Mock(wraps=self.path)

    def run_cli(self, *args):
        self.output.reset_mock()
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", [str(SCRIPT), *args]),
            patch.object(GENERATOR, "ROOT", self.path.parent),
            patch.object(GENERATOR, "OUTPUT", self.output),
            patch.object(GENERATOR, "build", return_value=SCHEMA) as build,
            redirect_stdout(stdout), redirect_stderr(stderr),
        ):
            status = GENERATOR.main()
        return status, stdout.getvalue(), stderr.getvalue(), build

    def test_unknown_args_stop_before_schema_build(self):
        for args, unexpected in (
            (("--wrtie",), "--wrtie"),
            (("--write", "extra"), "extra"),
            (("--write", "--write"), "--write"),
            (("extra",), "extra"),
            (("--w",), "--w"),
            (("--help", "extra"), "extra"),
        ):
            with self.subTest(args=args):
                status, stdout, stderr, build = self.run_cli(*args)
                self.assertEqual(status, 2)
                self.assertEqual(stdout, "")
                self.assertIn("usage:", stderr)
                self.assertIn(f"{unexpected!r}", stderr)
                build.assert_not_called()
                self.assertEqual(self.output.method_calls, [])
                self.assertEqual(self.path.read_bytes(), GENERATED.encode())

    def test_help_does_not_build_or_access_output(self):
        for flag in ("-h", "--help"):
            with self.subTest(flag=flag):
                status, stdout, stderr, build = self.run_cli(flag)
                self.assertEqual((status, stderr), (0, ""))
                self.assertIn("usage:", stdout)
                self.assertIn("--write", stdout)
                build.assert_not_called()
                self.assertEqual(self.output.method_calls, [])

    def test_current_check_leaves_output_unchanged(self):
        status, stdout, stderr, build = self.run_cli()
        self.assertEqual((status, stdout, stderr), (0, "", ""))
        build.assert_called_once_with()
        self.output.write_text.assert_not_called()
        self.assertEqual(self.path.read_bytes(), GENERATED.encode())

    def test_stale_check_reports_without_writing(self):
        self.path.write_bytes(b"stale\n")
        status, stdout, stderr, build = self.run_cli()
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("is stale", stderr)
        self.assertIn("--write", stderr)
        build.assert_called_once_with()
        self.output.write_text.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b"stale\n")

    def test_write_updates_output_in_existing_format(self):
        self.path.write_bytes(b"stale\n")
        status, stdout, stderr, build = self.run_cli("--write")
        self.assertEqual((status, stdout, stderr), (0, "", ""))
        build.assert_called_once_with()
        self.assertEqual(self.path.read_bytes(), GENERATED.encode())
