import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "tools/a666-c0-nested-inventory/summarize_canonical_ci.py"
with patch.object(sys, "path", sys.path.copy()):
    RESULT_RE = runpy.run_path(str(SCRIPT))["RESULT_RE"]

OK = b"test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out"
FAILED = b"test result: FAILED. 12 passed; 3 failed; 4 ignored; 5 measured; 6 filtered out"


def results(data):
    return [match.groups() for match in RESULT_RE.finditer(data)]


class CanonicalResultLines(unittest.TestCase):
    def test_inline_example_is_not_a_test_result(self):
        self.assertEqual(results(b"example: " + OK), [])

    def test_only_lf_starts_another_line(self):
        for prefix in (b"\n ", b"\r", b"\t"):
            with self.subTest(prefix=prefix):
                self.assertEqual(results(prefix + OK), [])

    def test_counts_cannot_cross_lines(self):
        for separator in (b". ", b"passed; ", b"failed; ", b"ignored; ", b"measured; "):
            for newline in (b"\n", b"\r\n"):
                with self.subTest(separator=separator, newline=newline):
                    self.assertEqual(results(OK.replace(separator, separator + newline)), [])

    def test_summary_at_byte_zero_with_horizontal_spacing(self):
        self.assertEqual(results(OK.replace(b"; ", b";\t ")), [(b"ok", b"1", b"0", b"0", b"0", b"0")])

    def test_suites_after_headers_in_order_without_final_newline(self):
        data = b"running 1 test\n" + OK + b"; finished in 0.02s\r\nrunning 15 tests\r\n" + FAILED
        self.assertEqual(results(data), [
            (b"ok", b"1", b"0", b"0", b"0", b"0"),
            (b"FAILED", b"12", b"3", b"4", b"5", b"6"),
        ])
