"""Exercise the CI checker's libtest selection without running Cargo."""

from pathlib import Path
import runpy
import shlex
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check-rust-ci-test-split"
CHECKER = runpy.run_path(str(SCRIPT))
selection = CHECKER["selection"]
selects = CHECKER["selects"]


class RustCiSplitSelectionTests(unittest.TestCase):
    def test_equals_form_skip_matches_separate_argument(self):
        command = ["cargo", "test", "--workspace", "--locked", "--", "fixture", "--exact"]
        expected = (["--workspace"], ["fixture"], ["slow"], True, False)
        self.assertEqual(selection([*command, "--skip", "slow"]), expected)
        self.assertEqual(selection([*command, "--skip=slow"]), expected)

    def test_repeated_and_mixed_skip_forms_preserve_values_and_order(self):
        command = ["cargo", "test", "-p", "demo", "--lib", "--", "first",
                   "--skip=slow", "--skip", "mode=slow", "--skip=-literal",
                   "second", "--skip", "slow", "--skip=mode=slow"]
        self.assertEqual(selection(command),
                         (["-p", "demo", "--lib"], ["first", "second"],
                          ["slow", "mode=slow", "-literal", "slow", "mode=slow"], False, False))

    def test_empty_skip_matches_explicit_empty_argument(self):
        command = ["cargo", "test", "--workspace", "--"]
        expected = (["--workspace"], ["fixture"], [""], False, False)
        self.assertEqual(selection([*command, "--skip", "", "fixture"]), expected)
        self.assertEqual(selection([*command, "--skip=", "fixture"]), expected)

    def test_malformed_skip_and_other_unsupported_options_keep_diagnostic(self):
        for option in ("--skips=slow", "--skip:slow", "--skip-extra=slow", "--unknown"):
            with self.subTest(option=option):
                command = ["cargo", "test", "--workspace", "--", "fixture", option]
                with self.assertRaises(SystemExit) as error:
                    selection(command)
                self.assertEqual(str(error.exception),
                                 f"unhandled libtest option {option!r} in: {shlex.join(command)}")

    def test_equals_form_skip_excludes_only_matching_selected_tests(self):
        command = ["cargo", "test", "--workspace", "--"]
        _, filters, skips, exact, _ = selection([*command, "fixture", "--skip=slow"])
        self.assertFalse(selects("fixture::slow", filters, skips, exact))
        self.assertTrue(selects("fixture::fast", filters, skips, exact))
        self.assertFalse(selects("unrelated::fast", filters, skips, exact))

        _, filters, skips, exact, _ = selection(
            [*command, "fixture::slow", "fixture::slower", "--skip=fixture::slow", "--exact"])
        self.assertFalse(selects("fixture::slow", filters, skips, exact))
        self.assertTrue(selects("fixture::slower", filters, skips, exact))
        self.assertFalse(selects("fixture::slowest", filters, skips, exact))

    def test_normal_selection_without_skip(self):
        command = ["cargo", "test", "-p", "demo", "--locked", "--", "first", "--nocapture",
                   "--test-threads", "2", "second", "--test-threads=3", "--ignored"]
        self.assertEqual(selection(command), (["-p", "demo"], ["first", "second"], [], False, True))
