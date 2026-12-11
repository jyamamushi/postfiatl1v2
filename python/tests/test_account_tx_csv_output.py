import csv
from pathlib import Path
import runpy
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "postfiat-rpc-account-tx"
write_csv_output = runpy.run_path(str(SCRIPT))["write_csv_output"]
CSV_COLUMNS = [
    "endpoint_label", "endpoint_hash", "address", "tx_id", "block_height",
    "batch_kind", "batch_id", "transaction_index", "from", "to", "amount",
    "fee", "sequence", "accepted", "receipt_code",
]


class AccountTxCsvOutputTests(unittest.TestCase):
    def test_csv_row_count_excludes_skipped_rows(self):
        failed = {"ok": False, "rows": [{"tx_id": "failed"}]}
        later = {"ok": True, "label": "later", "rows": [{"tx_id": "later"}]}
        cases = (
            ("mixed", [{"tx_id": "first"}, None, {"tx_id": "second"}], ["first", "second"]),
            ("all skipped", [None, "not a row"], []),
            ("non-list", None, []),
        )
        for name, rows, expected_ids in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "history.csv"
                source = {"ok": True, "label": "chosen", "rows": rows}
                result = write_csv_output(path, [failed, source, later])

                with path.open(encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle)
                    self.assertEqual(reader.fieldnames, CSV_COLUMNS)
                    written = [(row["tx_id"], row["endpoint_label"]) for row in reader]
                self.assertEqual(written, [(tx_id, "chosen") for tx_id in expected_ids])
                self.assertEqual(result["csv_row_count"], len(written))
                self.assertTrue(result["csv_written"])
                self.assertEqual(result["csv_source_endpoint_label"], "chosen")
                self.assertIsNone(result["csv_error"])

        with self.subTest(case="no successful source"), tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.csv"
            result = write_csv_output(path, [failed, {"ok": False}])
            self.assertFalse(path.exists())
            self.assertFalse(result["csv_written"])
            self.assertEqual(result["csv_row_count"], 0)
            self.assertIsNone(result["csv_source_endpoint_label"])
            self.assertEqual(result["csv_error"], "no successful endpoint report")
