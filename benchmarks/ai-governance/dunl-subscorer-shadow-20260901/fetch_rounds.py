#!/usr/bin/env python3
"""Fetch the frozen testnet rounds 12-19 for the sub-scorer shadow evaluation.

Drives the fork's own replay harness (``scripts/replay_model_candidate.py``
in the read-only ``dynamic-unl-scoring`` clone) ``fetch`` path for each
round, then additionally fetches ``outputs/validator_scores.json`` from the
same route family (the harness's fetch list predates that artifact), plus
the two files v12-era rounds publish for diversity formula v1:
``inputs/diversity_inputs.json`` (input route) and
``outputs/final_scores.json``. Those two are required exactly when the
round's manifest pins ``code.diversity_formula`` (what
``shadow_eval.py --scorer-version 3`` requires); older rounds may lack
them. The fetched data lands in ``rounds/`` (gitignored); a committed
``rounds-manifest.json`` records the per-file SHA-256 of everything fetched
so the exact inputs of the evaluation are pinned without redistributing the
round artifacts.

Usage (from this directory, venv with the fork's parser deps):

    .venv/bin/python fetch_rounds.py            # rounds 12-19
    .venv/bin/python fetch_rounds.py --rounds 12 13
    .venv/bin/python fetch_rounds.py --rounds 28  # not bare python3: needs python-dotenv, openai, pydantic (work server: the ~/repos/postfiatl1v2-e1 fetch venv)

Rounds 9-11 predate the frozen-input-package contract on testnet and are
not replayable; do not extend the range downward.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
FORK_ROOT = Path.home() / "repos" / "dynamic-unl-scoring"
NETWORK = "testnet"
DEFAULT_ROUNDS = tuple(range(12, 20))
EXTRA_OUTPUT_FILES = ("outputs/validator_scores.json",)
# (path, route, manifest code section that makes the file required)
ERA_FILES = (
    ("inputs/diversity_inputs.json", "input", "diversity_formula"),
    ("outputs/final_scores.json", "output", "diversity_formula"),
)
MANIFEST_PATH = HERE / "rounds-manifest.json"
ROUNDS_DIR = HERE / "rounds"


def _load_harness():
    """Import the fork's replay harness read-only, never modifying the clone."""
    for path in (FORK_ROOT / "scripts", FORK_ROOT):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    return importlib.import_module("replay_model_candidate")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_previous_manifest(path: Path) -> tuple[dict[str, dict], list[dict]]:
    """Validate the saved data used to carry forward pins and failures."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, []
    except UnicodeDecodeError:
        raise ValueError("expected a UTF-8 manifest") from None
    except OSError as exc:
        raise ValueError(f"cannot read manifest: {exc.strerror}") from None

    def reject_constant(_: str) -> None:
        raise ValueError("non-JSON constant")

    try:
        previous = json.loads(raw, parse_constant=reject_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from None
    except (ValueError, RecursionError):
        raise ValueError("invalid or unsupported JSON") from None

    if not isinstance(previous, dict):
        raise ValueError("expected a manifest object")
    if previous.get("network") != NETWORK:
        raise ValueError(f"network must be {NETWORK}")
    rounds = previous.get("rounds")
    if not isinstance(rounds, dict):
        raise ValueError("rounds must be an object")
    for index, (key, entry) in enumerate(rounds.items(), start=1):
        if re.fullmatch(r"[1-9][0-9]*", key) is None:
            raise ValueError(f"rounds entry {index} must have a canonical positive decimal key")
        if not isinstance(entry, dict):
            raise ValueError(f"rounds entry {index} must be an object")

    failures = previous.get("failures")
    if not isinstance(failures, list):
        raise ValueError("failures must be an array")
    for index, failure in enumerate(failures):
        if not isinstance(failure, dict):
            raise ValueError(f"failures[{index}] must be an object")
        number = failure.get("round")
        if type(number) is not int or number <= 0:
            raise ValueError(f"failures[{index}].round must be a positive integer")
        # The fetcher writes null for a failure not tied to a specific file.
        file = failure.get("file")
        if file is not None and not isinstance(file, str):
            raise ValueError(f"failures[{index}].file must be a string or null when present")
    return rounds, failures


def fetch(rounds: list[int]) -> int:
    try:
        previous_rounds, previous_failures = _load_previous_manifest(MANIFEST_PATH)
    except ValueError as exc:
        print(f"{MANIFEST_PATH}: {exc}; fix the saved manifest before retrying.", file=sys.stderr)
        return 1

    harness = _load_harness()
    # Keep pins and failures for every round not being refreshed.
    fetched = {str(number) for number in rounds}
    manifest: dict = {
        "network": NETWORK,
        "service": harness.SERVICE_URLS[NETWORK],
        "harness": "dynamic-unl-scoring/scripts/replay_model_candidate.py fetch",
        "rounds": {key: entry for key, entry in previous_rounds.items() if key not in fetched},
        "failures": [failure for failure in previous_failures if str(failure["round"]) not in fetched],
    }
    exit_code = 0

    for round_number in rounds:
        print(f"fetching {NETWORK} round {round_number}...")
        status = harness.fetch_round(NETWORK, round_number, ROUNDS_DIR)
        round_dir = ROUNDS_DIR / f"{NETWORK}-r{round_number}"

        # The harness's fetch list stops at model_response/selected_unl;
        # validator_scores.json lives on the same outputs route, and the
        # v12-era files are required only where the manifest pins them.
        base = harness.SERVICE_URLS[NETWORK]
        manifest_path = round_dir / "runtime" / "execution_manifest.json"
        code = (
            json.loads(manifest_path.read_text()).get("code", {})
            if manifest_path.exists()
            else {}
        )
        extras = [(rel, "output", None) for rel in EXTRA_OUTPUT_FILES] + list(ERA_FILES)
        for rel_path, route, required_by in extras:
            prefix = f"{base}/api/scoring/rounds/{round_number}"
            url = f"{prefix}/input/{rel_path}" if route == "input" else f"{prefix}/{rel_path}"
            payload = harness._fetch_json(url)
            if payload is None and required_by is not None and required_by not in code:
                print(f"  {rel_path}: not published (round pins no {required_by})")
                continue
            if payload is None:
                print(f"  {rel_path}: MISSING")
                manifest["failures"].append(
                    {"round": round_number, "file": rel_path, "reason": "fetch failed"}
                )
                # The evaluation cannot run without this artifact.
                exit_code = 1
                continue
            target = round_dir / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(payload, indent=1))
            print(f"  {rel_path}: {target.stat().st_size} bytes")

        if status != 0:
            manifest["failures"].append(
                {"round": round_number, "file": None, "reason": "required files missing"}
            )
            exit_code = 1

        files = {}
        if round_dir.exists():
            for path in sorted(round_dir.rglob("*.json")):
                files[str(path.relative_to(round_dir))] = {
                    "sha256": _sha256(path),
                    "bytes": path.stat().st_size,
                }
        manifest["rounds"][str(round_number)] = files

    manifest["rounds"] = {
        key: manifest["rounds"][key]
        for key in sorted(manifest["rounds"], key=Decimal)
    }
    manifest["failures"].sort(key=lambda f: (f["round"], f.get("file") or ""))
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {MANIFEST_PATH.name} ({len(rounds)} rounds fetched, "
          f"{len(manifest['rounds'])} pinned, {len(manifest['failures'])} failures)")
    return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rounds", type=int, nargs="+", default=list(DEFAULT_ROUNDS),
        help="testnet round numbers to fetch (default: 12-19)",
    )
    args = parser.parse_args()
    return fetch(args.rounds)


if __name__ == "__main__":
    sys.exit(main())
