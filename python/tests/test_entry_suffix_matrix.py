"""Exhaustive four-round histories for a flagged validator."""

import unittest
from itertools import product

from postfiat_rpc import validator_entry_profile


PARAMETERS = {
    "schema": "postfiat.validator_entry_profile.parameters.v1",
    "strict_profile_rule": "entry_profile_v1",
    "required_clean_rounds": 3,
    "require_verified_domain": True,
}


def _history(states):
    return [
        {
            "round_number": number,
            "present": state != "absent",
            "domain_verified": state != "unverified",
            "final_score": 49 if state == "below" else 50,
            "score_cutoff": 50,
            "final_scores_sha256": f"{number:064x}",
        }
        for number, state in enumerate(states, start=1)
        if state != "omitted"
    ]


def _expected(states, verified, incumbent):
    # Count on the complete timeline, before omitted rounds disappear from input.
    suffix = 0
    for state in states:
        suffix = suffix + 1 if state == "clean" else 0

    eligible = verified and suffix >= 3
    reasons = ["flag_selects_strict_profile"]
    if eligible:
        reasons.append("strict_profile_met")
    if not verified:
        reasons.append("strict_domain_not_verified")
    if suffix < 3:
        reasons.append("strict_clean_rounds_below_required")
    if incumbent:
        reasons.append("incumbent_keeps_seat")

    entrant_seat = "may_take_new_seat" if eligible else "new_seat_withheld"
    return {
        "clean_rounds": suffix,
        "current_round": 5,
        "meets_strict_profile": eligible,
        "profile": "strict",
        "reasons": sorted(reasons),
        "schema": "postfiat.validator_entry_profile.decision.v2",
        "seat": "keeps_seat" if incumbent else entrant_seat,
        "shadow_only": True,
        "strict_profile_rule": "entry_profile_v1",
        "validator_id": "flagged",
    }


class EntrySuffixMatrixTest(unittest.TestCase):
    def test_flagged_seat_suffix_matrix(self) -> None:
        states = ("clean", "absent", "unverified", "below", "omitted")
        cases = 0
        for timeline in product(states, repeat=4):
            for verified, incumbent in product((False, True), repeat=2):
                cases += 1
                with self.subTest(timeline=timeline, verified=verified, incumbent=incumbent):
                    operator = {
                        "validator_id": "flagged",
                        "flag": "flag",
                        "current_round": 5,
                        "domain_verified": verified,
                        "incumbent": incumbent,
                        "history": _history(timeline),
                    }
                    expected = _expected(timeline, verified, incumbent)
                    forward = validator_entry_profile.evaluate(PARAMETERS, operator)
                    operator["history"] = _history(timeline)[::-1]
                    reverse = validator_entry_profile.evaluate(PARAMETERS, operator)
                    self.assertEqual(forward, expected)
                    self.assertEqual(reverse, expected)
        self.assertEqual(cases, 2500)
