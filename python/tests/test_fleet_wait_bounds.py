import math
from types import SimpleNamespace
import unittest

from postfiat_rpc.transparent_swap_latency import (
    CertifiedParent,
    PhaseTimeline,
    wait_for_certified_parent_six,
    wait_for_certified_parent_six_independent,
)


class ClockReached(AssertionError):
    pass


def sentinel_clock() -> float:
    raise ClockReached("reached the clock")


class FleetWaitBoundsTests(unittest.TestCase):
    def test_bad_budget_never_starts_polling(self) -> None:
        validators = tuple(f"node{i}" for i in range(6))
        session = SimpleNamespace(validators=validators, clients=dict.fromkeys(validators))
        target = CertifiedParent(1, "block", "root")
        timeline = PhaseTimeline()
        for observe in (wait_for_certified_parent_six, wait_for_certified_parent_six_independent):
            for value in (math.nan, math.inf, -math.inf, 0, -1):
                for argument in ("timeout_seconds", "initial_wait_seconds", "max_wait_seconds"):
                    with self.subTest(function=observe.__name__, value=value, argument=argument):
                        with self.assertRaises(ValueError):
                            observe(
                                session, target, timeline, clock=sentinel_clock, **{argument: value}
                            )
            with self.subTest(function=observe.__name__, bounds="equal"):
                with self.assertRaises(ClockReached):
                    observe(
                        session, target, timeline, clock=sentinel_clock,
                        initial_wait_seconds=0.1, max_wait_seconds=0.1,
                    )
