import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/check-a666-public-adapter-readiness"
CHECKER = runpy.run_path(str(SCRIPT))
validate_deprecation_state = CHECKER["validate_deprecation_state"]
validate_public_implementation = CHECKER["validate_public_implementation"]


def passing_plan() -> str:
    return "\n".join(f"| `G{gate}` gate | condition | PASS |" for gate in range(8))


def test_qualified_adapters_do_not_force_complete_deprecation() -> None:
    validate_deprecation_state(
        deprecated=False,
        all_qualified=True,
        plan=passing_plan(),
    )


def test_deprecation_requires_every_adapter() -> None:
    with pytest.raises(SystemExit, match="all six adapters are qualified"):
        validate_deprecation_state(
            deprecated=True,
            all_qualified=False,
            plan=passing_plan(),
        )


def test_deprecation_requires_every_canonical_acceptance_gate() -> None:
    incomplete_plan = "\n".join(
        f"| `G{gate}` gate | condition | {'OPEN' if gate == 7 else 'PASS'} |"
        for gate in range(8)
    )
    with pytest.raises(SystemExit, match="records a passing G7"):
        validate_deprecation_state(
            deprecated=True,
            all_qualified=True,
            plan=incomplete_plan,
        )


def test_deprecation_accepts_all_adapters_and_all_gates() -> None:
    validate_deprecation_state(
        deprecated=True,
        all_qualified=True,
        plan=passing_plan(),
    )


def test_multiple_public_implementation_paths_are_checked() -> None:
    validate_public_implementation(
        "test-adapter",
        "scripts/check-a666-public-adapter-readiness; "
        "docs/status/A666-PUBLIC-ADAPTER-READINESS-20260802.json",
    )


def test_missing_public_implementation_path_is_rejected() -> None:
    with pytest.raises(SystemExit, match="does not exist: missing-public-adapter.rs"):
        validate_public_implementation(
            "test-adapter",
            "scripts/check-a666-public-adapter-readiness; missing-public-adapter.rs",
        )


@pytest.fixture
def readiness_document() -> dict:
    return json.loads(CHECKER["READINESS"].read_text(encoding="utf-8"))


def run_readiness(tmp_path: Path, document: dict) -> subprocess.CompletedProcess[str]:
    for source in (SCRIPT, CHECKER["PLAN"]):
        target = tmp_path / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    readiness = tmp_path / CHECKER["READINESS"].relative_to(ROOT)
    readiness.parent.mkdir(parents=True)
    readiness.write_text(json.dumps(document), encoding="utf-8")
    return subprocess.run(
        [sys.executable, tmp_path / SCRIPT.relative_to(ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("row", [None, "not-an-object"], ids=["null", "scalar"])
def test_malformed_readiness_adapter_row_has_cli_diagnostic(
    tmp_path: Path, readiness_document: dict, row: object
) -> None:
    readiness_document["required_adapters"][1] = row

    result = run_readiness(tmp_path, readiness_document)

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == (
        "a666 public-adapter readiness: required_adapters[1] must be an object\n"
    )


@pytest.mark.parametrize("case", ["valid", "missing", "duplicate", "qualification"])
def test_object_readiness_adapter_rows_keep_existing_checks(
    tmp_path: Path, readiness_document: dict, case: str
) -> None:
    rows = readiness_document["required_adapters"]
    if case == "missing":
        rows.pop()
    elif case == "duplicate":
        rows[1] = rows[0]
    elif case == "qualification":
        rows[0]["production_qualified"] = True

    result = run_readiness(tmp_path, readiness_document)

    if case == "valid":
        assert result.returncode == 0
        assert result.stdout == (
            "a666_public_adapter_readiness=ok qualified=0/6 stakehub_deprecated=false\n"
        )
        assert result.stderr == ""
    else:
        diagnostic = (
            f"{rows[0]['id']}: qualified status/boolean mismatch"
            if case == "qualification"
            else "required adapter set must be exact and duplicate-free"
        )
        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == f"a666 public-adapter readiness: {diagnostic}\n"
