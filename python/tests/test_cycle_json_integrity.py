"""JSON integrity at cycle packet input and output boundaries."""
import math

import pytest

from postfiat_rpc import z3_cycle as cycle


@pytest.mark.parametrize("reader", [cycle.read_json, cycle.artifact_bytes])
@pytest.mark.parametrize("fragment", [
    '{"count":1,"count":1}',
    r'[{"count":1,"\u0063ount":2}]',
    'NaN', 'Infinity', '-Infinity', '1e999',
], ids=["duplicate", "escaped", "nan", "positive", "negative", "overflow"])
def test_reject_ambiguous_json(tmp_path, reader, fragment):
    path = tmp_path / "packet.json"
    payload = fragment if fragment.startswith('{') else '{"rows":' + fragment + '}'
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(cycle.CycleError) as error:
        if reader is cycle.read_json:
            reader(path)
        else:
            reader(tmp_path, path.name)
    assert "count" not in str(error.value)
    assert fragment not in str(error.value)


@pytest.mark.parametrize("number", [math.nan, math.inf, -math.inf])
def test_invalid_write_leaves_path_available(tmp_path, number):
    path = tmp_path / "packet.json"
    with pytest.raises(cycle.CycleError) as error:
        cycle.write_new(path, {"rows": [{"value": number}]})
    assert str(number) not in str(error.value).lower()
    assert not path.exists()
    valid = {"rows": [{"value": 0.125}]}
    cycle.write_new(path, valid)
    with pytest.raises(cycle.CycleError, match="overwrite"):
        cycle.write_new(path, {})
    assert cycle.read_json(path) == valid


def test_preserve_exact_artifact_bytes(tmp_path):
    raw = b' {"value": 1.25e1, "nested": {"value": -0.5}}\r\n'
    path = tmp_path / "packet.json"
    path.write_bytes(raw)
    assert cycle.read_json(path) == {"value": 12.5, "nested": {"value": -0.5}}
    assert cycle.artifact_bytes(tmp_path, path.name) == raw
    binary = b'\xff\x00NaN'
    (tmp_path / "proof.bin").write_bytes(binary)
    assert cycle.artifact_bytes(tmp_path, "proof.bin") == binary
