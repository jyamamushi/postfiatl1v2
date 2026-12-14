import importlib.util
import unittest
from pathlib import Path


PACKAGER_PATH = (
    Path(__file__).resolve().parents[2]
    / "benchmarks" / "storage-scaling" / "package_packet.py"
)
SPEC = importlib.util.spec_from_file_location("storage_packet_capture_time", PACKAGER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load storage-scaling packet assembler")
PACKAGER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGER)


class StoragePacketCaptureTimeTests(unittest.TestCase):
    def test_date_only_capture_label_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "--captured-at"):
            PACKAGER.validate_capture_time("2024-02-29Z")

    def test_seconds_and_fractional_utc_labels_are_accepted(self):
        for fraction in ("", ".1", ".12", ".123", ".1234", ".12345", ".123456"):
            label = f"2024-02-29T23:59:59{fraction}Z"
            with self.subTest(label=label):
                self.assertIsNone(PACKAGER.validate_capture_time(label))

    def test_explicit_offsets_and_missing_utc_marker_are_rejected(self):
        for label in (
            "2024-02-29T12:34:56",
            "2024-02-29T12:34:56+00:00",
            "2024-02-29T12:34:56-05:00",
            "2024-02-29T12:34:56+00:00Z",
        ):
            with self.subTest(label=label):
                with self.assertRaisesRegex(ValueError, "--captured-at"):
                    PACKAGER.validate_capture_time(label)

    def test_noncanonical_label_shapes_are_rejected(self):
        for label in (
            "",
            "20240229T123456Z",
            "2024-W09-4T12:34:56Z",
            "2024-02-29 12:34:56Z",
            "2024-02-29t12:34:56Z",
            "2024-02-29T12:34Z",
            "2024-02-29T12:34:56z",
            "2024-02-29T12:34:56.Z",
            "2024-02-29T12:34:56,1Z",
            "2024-02-29T12:34:56.1234567Z",
            "2024-02-29T12:34:56.١Z",
            "2024-02-29T12:34:56Z\n",
        ):
            with self.subTest(label=label):
                with self.assertRaisesRegex(ValueError, "--captured-at"):
                    PACKAGER.validate_capture_time(label)

    def test_invalid_calendar_and_clock_values_are_rejected(self):
        for label in (
            "0000-02-29T12:34:56Z",
            "1900-02-29T12:34:56Z",
            "2025-02-29T12:34:56Z",
            "2024-04-31T12:34:56Z",
            "2024-13-01T12:34:56Z",
            "2024-02-29T24:00:00Z",
            "2024-02-29T12:60:00Z",
            "2024-02-29T12:34:60Z",
        ):
            with self.subTest(label=label):
                with self.assertRaisesRegex(ValueError, "--captured-at"):
                    PACKAGER.validate_capture_time(label)
