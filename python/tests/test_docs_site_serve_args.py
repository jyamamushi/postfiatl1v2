"""Exercise the docs preview CLI without building or starting a server."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path("scripts/docs-site-serve")
SOURCE = Path(__file__).resolve().parents[2] / SCRIPT
USAGE = "usage: scripts/docs-site-serve [--host HOST] [--port PORT]\n"


class DocsSiteServeArgsTest(unittest.TestCase):
    def run_preview(self, *args):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "site").mkdir()
            (root / "bin").mkdir()
            shutil.copyfile(SOURCE, root / SCRIPT)
            (root / "bin/dirname").symlink_to(shutil.which("dirname"))
            stub = root / "bin/python3"
            stub.write_text(
                "#!/bin/bash\nprintf '%s\\0' \"$@\" > preview-argv\n",
                encoding="utf-8",
            )
            stub.chmod(0o700)
            result = subprocess.run(
                ["/bin/bash", str(SCRIPT), *args],
                cwd=root,
                # An explicit SHELL keeps Bash from querying the login shell via NSS.
                env={"PATH": str(root / "bin"), "LC_ALL": "C", "SHELL": "/bin/bash"},
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            argv_log = root / "preview-argv"
            argv = argv_log.read_bytes() if argv_log.exists() else None
        return result, argv

    def assert_rejected(self, args, stderr):
        result, argv = self.run_preview(*args)
        self.assertEqual(
            (result.returncode, result.stderr, result.stdout, argv),
            (2, stderr, "", None),
        )

    def test_missing_option_values_report_usage(self):
        for option, next_option, next_value in (
            ("--host", "--port", "9091"),
            ("--port", "--host", "127.0.0.2"),
        ):
            for tail in ((), ("",), (next_option, next_value), ("--unknown",), ("-x",)):
                args = (option, *tail)
                with self.subTest(args=args):
                    self.assert_rejected(args, f"missing {option} value\n{USAGE}")

    def test_valid_options_and_defaults_reach_the_preview_stub(self):
        for args, host, port in (
            ((), "127.0.0.1", "8088"),
            (("--host", "localhost"), "localhost", "8088"),
            (("--port", "9091"), "127.0.0.1", "9091"),
            (("--host", "127.0.0.2", "--port", "9092"), "127.0.0.2", "9092"),
            (("--port", "9093", "--host", "::1"), "::1", "9093"),
        ):
            with self.subTest(args=args):
                result, argv = self.run_preview(*args)
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                expected = ("-m", "http.server", port, "--bind", host, "--directory", "site")
                self.assertEqual(argv, b"\0".join(arg.encode("ascii") for arg in expected) + b"\0")

    def test_unsupported_options_still_report_usage(self):
        for args in (("--unknown",), ("--port", "9091", "--unknown"), ("localhost",)):
            with self.subTest(args=args):
                self.assert_rejected(args, USAGE)
