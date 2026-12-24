import os
from unittest.mock import patch

import pytest

from postfiat_ops.safe_rollout import atomic_write_json


@pytest.mark.parametrize("existing", [False, True], ids=["absent", "existing"])
@pytest.mark.parametrize("operation", ["json.dump", "os.fsync", "os.replace"])
def test_checkpoint_retry(tmp_path, existing, operation):
    path = tmp_path / "checkpoint.json"
    previous = b'{"step": 1}\n'
    if existing:
        path.write_bytes(previous)
    checkpoint = {"step": 2, "done": False}
    failure = OSError("checkpoint write failed")
    with patch(f"postfiat_ops.safe_rollout.{operation}", side_effect=failure):
        with pytest.raises(OSError) as exc:
            atomic_write_json(path, checkpoint)
    assert exc.value is failure
    if existing:
        assert path.read_bytes() == previous
    else:
        assert not path.exists()
    assert set(tmp_path.iterdir()) == ({path} if existing else set())

    atomic_write_json(path, checkpoint)
    assert path.read_bytes() == b'{\n  "done": false,\n  "step": 2\n}\n'
    assert list(tmp_path.iterdir()) == [path]


def test_checkpoint_collision_preserves_temporary_file(tmp_path):
    path = tmp_path / "checkpoint.json"
    temporary = tmp_path / f".checkpoint.json.tmp-{os.getpid()}"
    contents = b"other writer\x00\xff"
    temporary.write_bytes(contents)

    with pytest.raises(FileExistsError):
        atomic_write_json(path, {"step": 2})
    assert temporary.read_bytes() == contents
    assert not path.exists()
