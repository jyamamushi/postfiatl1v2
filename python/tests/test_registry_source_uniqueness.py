"""Archived registry sources must be unambiguous before receipts are read."""

import hashlib
import json

import pytest

from postfiat_rpc import genesis_registry


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "reversed"])
@pytest.mark.parametrize(
    "collision, error",
    [
        ("score", "duplicate score master key"),
        ("map", "duplicate validator map master key"),
        ("evidence", "duplicate evidence validator ID"),
        ("none", "receipt set must be nonempty"),
    ],
)
def test_registry_source_uniqueness(tmp_path, collision, error, reverse):
    scores = []
    validators = {}
    evidence = []
    for i in ([1, 0] if reverse else [0, 1]):
        scores.append({
            "master_key": "key0" if collision == "score" else f"key{i}",
            "consensus": 80 + i,
            "reliability": 80,
            "software": 80,
            "diversity": 80,
            "identity": 80,
        })
        validators[f"v{i}"] = {"master_key": "key0" if collision == "map" else f"key{i}"}
        evidence.append({
            "validator_id": "v0" if collision == "evidence" else f"v{i}",
            "rank": i,
        })

    files = {
        "inputs/model_request.json": {
            "messages": [{"role": "user", "content": "VALIDATOR DATA: " + json.dumps(evidence)}]
        },
        "inputs/previous_unl.json": {"unl": []},
        "inputs/validator_map.json": validators,
        "outputs/model_response.json": {},
        "outputs/selected_unl.json": {"unl": []},
        "outputs/validator_scores.json": {"validator_scores": scores},
        "runtime/execution_manifest.json": {
            "code": {"selector": {"parameters": {"score_cutoff": 50}}}
        },
    }
    round_dir = tmp_path / "rounds" / "testnet-r1"
    digests = {}
    for name, document in files.items():
        path = round_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(document).encode()
        path.write_bytes(data)
        digests[name] = {"sha256": hashlib.sha256(data).hexdigest()}
    manifest = tmp_path / "rounds-manifest.json"
    manifest.write_text(json.dumps({"rounds": {"1": digests}}))
    receipts = tmp_path / "receipts.json"
    receipts.write_text('{"receipts": []}')

    with pytest.raises(ValueError) as exc:
        genesis_registry.build_registry(round_dir, receipts)
    assert str(exc.value) == error
