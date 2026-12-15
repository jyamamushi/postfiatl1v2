import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "tools/a666-c0-nested-inventory/survey_nested.py"
parse_status = runpy.run_path(str(SCRIPT))["parse_status"]


def parse(records):
    with patch.dict(parse_status.__globals__, git=lambda worktree, args: records):
        return parse_status(Path("fixture"))


class NestedStatusRecordsTest(unittest.TestCase):
    def test_rename_source_is_not_an_extra_change(self):
        self.assertEqual(
            parse("R  new name\0old name\0?? next\0"),
            ([{"status": "R ", "location": "new name"}], ["next"]),
        )

    def test_source_is_opaque_and_only_one_field_is_consumed(self):
        for status in ("C ", " R", " C", "RM"):
            with self.subTest(status=status):
                self.assertEqual(
                    parse(f"{status} new file\0?? source\0 M edited file\0"),
                    ([
                        {"status": status, "location": "new file"},
                        {"status": " M", "location": "edited file"},
                    ], []),
                )

    def test_destination_uses_safe_location(self):
        path = "directory/" + "a" * 64
        safe = parse_status.__globals__["safe_location"](path)
        self.assertNotEqual(safe, path)
        self.assertEqual(parse(f"R  {path}\0old\0"), ([{"status": "R ", "location": safe}], []))

    def test_empty_and_ordinary_untracked(self):
        self.assertEqual(parse(""), ([], []))
        self.assertEqual(parse("?? new file\0?? other\0"), ([], ["new file", "other"]))
