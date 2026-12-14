import runpy
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RENDER = runpy.run_path(str(ROOT / "scripts/docs-handoffs-index"))["render"]


class HandoffIndexTests(unittest.TestCase):
    def render_rows(self, handoffs):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for name, title in handoffs.items():
                (path / name).write_text(title + "\n", encoding="utf-8")
            return [line for line in RENDER(path).splitlines() if line.startswith("| 2026-")]

    def test_link_label_escapes_literal_brackets(self):
        rows = self.render_rows({
            "2026-12-01___test__ordinary.md": "# Plain title",
            "2026-12-02___test__fallback_title.md": "No heading",
            "2026-12-03___test__handoff.md": r"# Status ] draft [ next | notes \[raw] \\",
        })
        self.assertEqual(rows, [
            r"| 2026-12-03 | `test` | [Status \] draft \[ next \| notes \\\[raw\] \\\\]"
            "(2026-12-03___test__handoff.md) |",
            "| 2026-12-02 | `test` | [Fallback title](2026-12-02___test__fallback_title.md) |",
            "| 2026-12-01 | `test` | [Plain title](2026-12-01___test__ordinary.md) |",
        ])

    def test_link_label_escapes_literal_brackets_outside_code_spans(self):
        rows = self.render_rows({
            "2026-12-01___test__nested.md": "# [outer [inner]] with `]` and ``x`[y]`` then `unclosed [",
        })
        self.assertEqual(rows, [
            r"| 2026-12-01 | `test` | [\[outer \[inner\]\] with `]` and ``x`[y]`` then `unclosed \[]"
            "(2026-12-01___test__nested.md) |",
        ])

    def test_link_label_without_brackets_keeps_existing_escapes(self):
        rows = self.render_rows({
            "2026-12-01___test__plain.md": r"# Release `v2` | path\name",
        })
        self.assertEqual(rows, [
            r"| 2026-12-01 | `test` | [Release `v2` \| path\\name](2026-12-01___test__plain.md) |",
        ])
