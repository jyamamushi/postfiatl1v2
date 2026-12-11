"""Tests for the lint debt report's production-line filter."""

import runpy
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
split_prod_lines = runpy.run_path(str(REPO / "scripts" / "lint-debt-report"))["split_prod_lines"]


class SplitProdLinesTests(unittest.TestCase):
    def test_external_test_module_keeps_later_production_lines(self):
        before = "fn before() {}"
        after = "fn after() {}"
        lines = [
            before,
            "#[cfg(test)]",
            "mod tests;",
            after,
            "#[cfg(test)]",
            "mod tests {",
            "    fn test_only() {}",
            "}",
        ]
        self.assertEqual(split_prod_lines(Path("src/lib.rs"), lines), [before, after])
        self.assertEqual(split_prod_lines(Path("tests/integration.rs"), lines), [])

    def test_cfg_test_include_still_excludes_the_tail(self):
        production = "fn production() {}"
        lines = [production, "#[cfg(test)]", 'include!("test_cases.rs");']
        self.assertEqual(split_prod_lines(Path("src/lib.rs"), lines), [production])
