import hashlib
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


TOOL = Path(__file__).resolve().parents[2] / "tools/a666-c0-nested-inventory"


class NestedDocLocationsTest(unittest.TestCase):
    def audit(self, *records, paths=()):
        with patch.object(sys, "path", sys.path.copy()), patch.dict(sys.modules):
            module = runpy.run_path(str(TOOL / "audit_nested_docs.py"))
        audit = module["dead_script_reference_audit"]
        output = "".join(f"{module['CURRENT_COMMIT']}:{row}\n" for row in records)
        with patch.dict(audit.__globals__, git_bytes=lambda *a, **kw: output.encode("utf-8")):
            return audit(set(paths))

    def test_colon_in_document_location(self):
        result = self.audit(
            "docs/a:b.md:12:scripts/gone",
            "docs/a:b.md:19:scripts/gone",
            "docs/a:b.md:20:scripts/present",
            paths={"scripts/present"},
        )
        self.assertEqual(result["active_docs"], [
            {"location": "docs/a:b.md", "missing_script": "scripts/gone"},
        ])
        self.assertEqual(result["unique_missing_location_reference_pairs"], 1)
        self.assertEqual(result["affected_active_document_count"], 1)
        self.assertEqual(result["active_docs_missing_pairs"], 1)
        self.assertEqual(result["archived_docs_missing_pairs"], 0)
        self.assertEqual(result["unique_missing_script_count"], 1)
        self.assertFalse(result["semantic_objective_present"])

    def test_renamed_document_matches_redacted_audit(self):
        marker = "a" * 64
        destination = f"docs/{marker}/guide:setup.md"
        records = f"R  {destination}\0?? source.md\0?? new.md\0"
        parse_status = runpy.run_path(str(TOOL / "survey_nested.py"))["parse_status"]
        with patch.dict(parse_status.__globals__, git=lambda worktree, args: records):
            dirty, untracked = parse_status(Path("fixture"))

        audit = self.audit(
            f"{destination}:12:scripts/gone",
            f"{destination}:19:scripts/gone",
            f"{destination}:20:scripts/present",
            paths={"scripts/present"},
        )
        digest = hashlib.sha256(marker.encode()).hexdigest()[:12]
        expected = f"docs/<redacted-tokenlike-name-sha256-{digest}>/guide:setup.md"
        self.assertEqual(dirty, [{"status": "R ", "location": expected}])
        self.assertEqual(untracked, ["new.md"])
        self.assertEqual(audit["active_docs"], [
            {"location": expected, "missing_script": "scripts/gone"},
        ])
        self.assertEqual(audit["unique_missing_location_reference_pairs"], 1)
        self.assertEqual(audit["affected_active_document_count"], 1)
        self.assertNotIn(marker, repr((dirty, untracked)))
        self.assertNotIn(marker, repr(audit))

    def test_archive_only(self):
        result = self.audit("docs/archive/a:b:c.md:2:scripts/old")
        self.assertEqual(result["archived_docs"], [
            {"location": "docs/archive/a:b:c.md", "missing_script": "scripts/old"},
        ])
        self.assertEqual(result["archived_docs_missing_pairs"], 1)
        self.assertEqual(result["active_docs_missing_pairs"], 0)
        self.assertEqual(result["affected_active_document_count"], 0)
        self.assertEqual(result["unique_missing_script_count"], 0)
        self.assertTrue(result["semantic_objective_present"])

    def test_plain_path_and_trailing_punctuation(self):
        result = self.audit("docs/plain.md:5:scripts/missing/.")
        self.assertEqual(result["active_docs"], [
            {"location": "docs/plain.md", "missing_script": "scripts/missing"},
        ])

    def test_both_fields_are_sanitized(self):
        name = "a" * 64
        result = self.audit(f"docs/{name}.md:1:scripts/{name}")
        pair, = result["active_docs"]
        self.assertTrue(pair["location"].startswith("docs/<redacted-tokenlike-name-"))
        self.assertTrue(pair["missing_script"].startswith("scripts/<redacted-tokenlike-name-"))
