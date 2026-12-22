"""NC1: a request the engine will refuse is refused before anything is paid.

The hosted payment gate and the pay-per-call (x402) route both ask
``_paid_preflight`` before they spend a credit, a seat call or a payment. It
used to look only at whether ``items`` was a list, so a badly written size
inside the list went through payment first and was refused after it.

Invariants
  P1 every calculate_takeoff request the engine answers with status "error" is
     answered by the preflight with that same error;
  P2 every request the engine can answer (including partial and indeterminate
     takeoffs) passes: the preflight returns None;
  P3 the preflight never changes the caller's request and never touches the
     instance's own (gated) process;
  P4 other actions are not its business.
"""
import asyncio
import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from src.core import EXAMPLE_REQUEST, build  # noqa: E402


def slab(length, id="s"):
    return {"id": id, "assembly": "concrete_slab", "unit_system": "SI",
            "dimensions": {"length": length, "width": {"value": "2", "unit": "m"},
                           "thickness": {"value": "100", "unit": "mm"}}}


GOOD = slab({"value": "1.2", "unit": "m"}, id="good")
REFUSED = {
    "ambiguous text": [slab("1,200 m")],
    "ambiguous value": [slab({"value": "1,200", "unit": "m"})],
    "no unit": [slab("20")],
    "foot mark": [slab("20'")],
    "words": [slab("twenty m")],
    "unknown unit": [slab({"value": "20", "unit": "parsecs"})],
    "zero": [slab({"value": "0", "unit": "m"})],
    "negative": [slab({"value": "-3", "unit": "m"})],
    "bad size after a good item": [GOOD, slab("1,200 m")],
    "bad count": [{"id": "p", "assembly": "paint", "unit_system": "SI",
                   "dimensions": {"area": {"value": "9", "unit": "m2"}, "coats": "1,5"}}],
    "bad waste": [{**GOOD, "waste_override": "7,5"}],
    "no unit system": [{**slab({"value": "4", "unit": "m"}), "unit_system": "cubits"}],
    "item not an object": ["slab"],
    "repeated id": [GOOD, GOOD],
    "empty list": [],
    "items missing": None,
}
ANSWERED = {
    "example": EXAMPLE_REQUEST["items"],
    "1200 m": [slab({"value": "1200", "unit": "m"})],
    "1.2 m": [GOOD],
    "missing dimension": [{"id": "m", "assembly": "concrete_slab", "unit_system": "SI",
                           "dimensions": {"length": {"value": "1", "unit": "m"}}}],
    "one unknown assembly": [GOOD, {"id": "x", "assembly": "moon_base"}],
}


def run(coro):
    return asyncio.run(coro)


def without_time(answer):
    return {k: v for k, v in answer.items() if k != "timestamp"}


class PaidPreflight(unittest.TestCase):
    def test_p1_engine_error_is_the_preflight_answer(self):
        for name, items in REFUSED.items():
            with self.subTest(name):
                payload = {"action": "calculate_takeoff", "items": items, "options": {}}
                engine = run(build().process(deepcopy(payload)))
                self.assertEqual(engine["status"], "error", engine)
                early = run(build()._paid_preflight(payload))
                self.assertIsNotNone(early, "reached payment")
                self.assertEqual(without_time(early), without_time(engine))
        bad_options = {"action": "calculate_takeoff", "items": [GOOD], "options": None}
        self.assertEqual(run(build()._paid_preflight(bad_options))["field"], "options")

    def test_p2_answerable_requests_pass(self):
        for name, items in ANSWERED.items():
            with self.subTest(name):
                payload = {"action": "calculate_takeoff", "items": items, "options": {}}
                self.assertEqual(run(build().process(deepcopy(payload)))["status"], "ok")
                self.assertIsNone(run(build()._paid_preflight(payload)))

    def test_p3_no_side_effects(self):
        core = build()

        async def gated(_payload):
            raise AssertionError("the preflight called the gated process")
        core.process = gated
        for items in (REFUSED["ambiguous text"], ANSWERED["example"]):
            payload = {"action": "calculate_takeoff", "items": deepcopy(items), "options": {}}
            before = deepcopy(payload)
            run(core._paid_preflight(payload))
            self.assertEqual(payload, before)

    def test_p4_other_actions_pass(self):
        for payload in ({"action": "list_assemblies"}, {"action": "nope"}, "text", None):
            self.assertIsNone(run(build()._paid_preflight(payload)))


if __name__ == "__main__":
    unittest.main()
