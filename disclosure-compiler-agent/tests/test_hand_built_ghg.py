"""HB1-HB4: a hand-built ghg_result is refused with the call that fixes it.

HB1 A ghg_result object with no audit_sha256 (floats or strings, in any shape)
    is refused as GHGVerificationError on ghg_result.audit_sha256 with value
    None, before any of its values are read, and the message says it is not a
    ghg-ledger result and how to get one or to leave ghg_result out.
HB2 That refusal, and a failed verification, carry next_calls naming
    ghg-ledger calculate_inventory.
HB3 A tampered real result is still refused; the message says to pass it
    unchanged.
HB4 A real result still compiles; leaving ghg_result out still drafts with
    gaps; a float in company_facts is still refused as before.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.core import NEXT_CALLS, build  # noqa: E402
from test_core import applicable, facts, real_ghg_result  # noqa: E402


def call(core, ghg_result, framework="esrs-e1", company_facts=None):
    payload = {"action": "compile_disclosure", "framework": framework,
               "company_facts": company_facts if company_facts is not None
               else facts(), "options": applicable(framework)}
    if ghg_result is not None:
        payload["ghg_result"] = ghg_result
    return asyncio.run(build().process(payload))


class HandBuiltGHG(unittest.TestCase):
    def test_hb1_float_hand_built_refused_as_not_a_ledger_result(self):
        for shape in ({"esrs_e1": {"gross_scope_1": 12.5}},
                      {"esrs_e1": {"gross_scope_1": "12.5"}},
                      {"scope_1": {"value": 3.2}, "total_co2e_t": 9.1},
                      {"line_items": [{"co2e_t": 1.5}]}):
            answer = call(None, shape)
            self.assertEqual(answer["status"], "error", shape)
            self.assertEqual(answer["error_type"], "GHGVerificationError")
            self.assertEqual(answer["field"], "ghg_result.audit_sha256")
            self.assertIsNone(answer["value"])
            self.assertIn("not a ghg-ledger calculate_inventory result",
                          answer["message"])
            self.assertIn("leave ghg_result out", answer["message"])
            self.assertNotIn("binary float", answer["message"])
            self.assertNotIn("data", answer)

    def test_hb2_refusal_carries_next_calls(self):
        answer = call(None, {"esrs_e1": {"gross_scope_1": 12.5}})
        self.assertEqual(answer["next_calls"], NEXT_CALLS)
        self.assertEqual(answer["next_calls"][0]["agent"], "ghg-ledger")
        self.assertEqual(answer["next_calls"][0]["tool"], "calculate_inventory")

    def test_hb3_tampered_real_result_still_refused(self):
        ghg = real_ghg_result()
        ghg["esrs_e1"] = dict(ghg["esrs_e1"], gross_scope_1="999.000000")
        answer = call(None, ghg)
        self.assertEqual(answer["status"], "error")
        self.assertEqual(answer["error_type"], "GHGVerificationError")
        self.assertEqual(answer["field"], "ghg_result.audit_sha256")
        self.assertIn("unchanged", answer["message"])
        self.assertEqual(answer["next_calls"], NEXT_CALLS)

    def test_hb4_real_result_and_omitted_result_unchanged(self):
        ok = call(None, real_ghg_result())
        self.assertEqual(ok["status"], "ok")
        self.assertNotIn("next_calls", ok)
        gaps = call(None, None)
        self.assertEqual(gaps["status"], "ok")
        self.assertIn("next_calls", gaps)
        bad_facts = dict(facts(), scope_1_tco2e=12.5)
        refused = call(None, real_ghg_result(), company_facts=bad_facts)
        self.assertEqual(refused["field"], "company_facts.scope_1_tco2e")
        self.assertIn("binary float", refused["message"])
        self.assertNotIn("next_calls", refused)


if __name__ == "__main__":
    unittest.main()
