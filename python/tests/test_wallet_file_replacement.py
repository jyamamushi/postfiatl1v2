import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from postfiat_rpc import wallet


def assert_private_file(path: Path, expected: bytes) -> None:
    assert list(path.parent.iterdir()) == [path]
    assert path.read_bytes() == expected
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_encoding_failure_leaves_absent_file_absent(tmp_path):
    path = tmp_path / "nested" / "wallet"
    with pytest.raises(UnicodeEncodeError):
        wallet._write_private_text(path, "invalid\ud800")
    assert not list(path.parent.iterdir())


def test_encoding_failure_preserves_existing_file(tmp_path):
    path = tmp_path / "wallet"
    wallet._write_private_text(path, "previous\n")
    with pytest.raises(UnicodeEncodeError):
        wallet._write_private_text(path, "invalid\ud800")
    assert_private_file(path, b"previous\n")


def test_json_replace_failure_cleans_up_and_allows_retry(tmp_path):
    path = tmp_path / "nested" / "wallet.json"
    wallet._write_json(path, {"old": True})
    value = {"z": 2, "a": 1}
    expected = b'{\n  "a": 1,\n  "z": 2\n}\n'

    def fail_replace(source, destination):
        temporary = Path(source)
        assert temporary.parent == path.parent
        assert temporary != path == destination
        assert temporary.read_bytes() == expected
        assert stat.S_IMODE(temporary.stat().st_mode) == 0o600
        raise OSError("replace failed")

    with patch.object(wallet.os, "replace", fail_replace):
        with pytest.raises(OSError, match="replace failed"):
            wallet._write_json(path, value)
    assert_private_file(path, b'{\n  "old": true\n}\n')
    wallet._write_json(path, value)
    assert_private_file(path, expected)


def test_open_reader_keeps_previous_complete_file(tmp_path):
    path = tmp_path / "wallet"
    wallet._write_private_text(path, "previous\n")
    with path.open("rb") as reader:
        wallet._write_private_text(path, "café\n")
        assert reader.read() == b"previous\n"
    assert_private_file(path, b"caf\xc3\xa9\n")
