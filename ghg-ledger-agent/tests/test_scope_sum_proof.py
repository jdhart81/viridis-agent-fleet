"""GH10 scope-sum check, backed by the Lean proof P10.InventoryPartition.

SP1 Every calculate_inventory result passes the check, and verify_result reports it.
SP2 Each scope total equals the sum of its own determinate lines; line counts are right.
SP3 Moving kg between scopes while keeping the grand total (which the total-only
    GH9 check cannot see) makes the check, and verify_result, fail.
SP4 The tonnes view is the kg view divided by 1000, exactly; a drifted tonne fails.
SP5 Market-based Scope 2 is a second partition: checked when complete, skipped
    (without failing) when indeterminate.
SP6 Indeterminate lines are outside every scope total and do not break the check.
SP7 A malformed result reads as valid=False with an error, never an exception.
SP8 calculate_inventory fails loud (internal error) if the check ever fails.
SP9 The check adds nothing to calculate_inventory's output, so audit hashes,
    prices and free-call counting are unchanged.
SP10 The proof citation names the theorem, repository, commit and file digests.
"""

import asyncio
import re
import unittest
from copy import deepcopy
from decimal import Decimal
from unittest import mock

import src.core as core_module
from src.core import EXAMPLE_REQUEST, SCOPE_SUM_PROOF, build


def call(core, payload):
    return asyncio.run(core.process(payload))


MIXED = [
    {"id": "diesel", "activity_type": "stationary_combustion_diesel",
     "quantity": "400", "unit": "gallons", "region": "US", "year": 2025},
    {"id": "gas", "activity_type": "stationary_combustion_natural_gas",
     "quantity": "120", "unit": "mmbtu", "region": "US", "year": 2025},
    {"id": "grid", "activity_type": "purchased_electricity",
     "quantity": "12000", "unit": "kWh", "region": "US", "year": 2023,
     "market_factor": {"kg_co2e_per_unit": "0.2", "unit": "kWh",
                       "source": "supplier disclosure"}},
    {"id": "flights", "activity_type": "business_travel_air",
     "quantity": "5000", "unit": "passenger_mile", "region": "US", "year": 2025,
     "flight_haul": "medium"},
    {"id": "trash", "activity_type": "waste_landfilled_mixed_msw",
     "quantity": "3", "unit": "short_ton", "region": "US", "year": 2025},
]


class ScopeSumProof(unittest.TestCase):
    def setUp(self):
        self.core = build()

    def calculate(self, activities, options=None):
        response = call(self.core, {"action": "calculate_inventory",
                                    "activities": activities,
                                    "options": options or {}})
        self.assertEqual(response["status"], "ok", response)
        return response["data"]

    def verify(self, result):
        response = call(self.core, {"action": "verify_result", "result": result})
        self.assertEqual(response["status"], "ok", response)
        return response["data"]

    def test_SP1_every_result_passes_and_verify_reports_it(self):
        result = self.calculate(EXAMPLE_REQUEST["activities"])
        verdict = self.verify(result)
        self.assertTrue(verdict["valid"], verdict)
        check = verdict["scope_sum_check"]
        self.assertTrue(check["valid"], check)
        self.assertIsNone(check["error"])
        self.assertEqual(check["rounding"], {"line_precision_kg_co2e": "0.001",
                                             "line_rounding": "ROUND_HALF_UP",
                                             "sum_tolerance_kg_co2e": "0"})
        self.assertEqual(check["proof"], SCOPE_SUM_PROOF)

    def test_SP2_each_scope_is_the_sum_of_its_own_lines(self):
        result = self.calculate(MIXED)
        check = self.verify(result)["scope_sum_check"]
        self.assertTrue(check["valid"], check)
        expected = {"scope_1": ("diesel", "gas"), "scope_2_location_based": ("grid",),
                    "scope_3": ("flights", "trash")}
        by_id = {line["id"]: Decimal(line["kg_co2e"]) for line in result["line_items"]}
        for key, ids in expected.items():
            row = check["scopes"][key]
            self.assertEqual(row["line_count"], len(ids))
            self.assertTrue(row["matches"])
            self.assertEqual(Decimal(row["sum_of_lines"]),
                             sum((by_id[i] for i in ids), Decimal("0")))
            self.assertEqual(row["reported"], result["scope_totals_kg_co2e"][key])
        self.assertEqual(Decimal(check["grand_total"]["sum_of_scopes"]),
                         sum(by_id.values(), Decimal("0")))
        self.assertTrue(check["grand_total"]["matches"])

    def test_SP3_moving_kg_between_scopes_is_caught(self):
        result = self.calculate(MIXED)
        tampered = deepcopy(result)
        scopes = tampered["scope_totals_kg_co2e"]
        shift = Decimal("100.000")
        scopes["scope_1"] = format(Decimal(scopes["scope_1"]) + shift, "f")
        scopes["scope_3"] = format(Decimal(scopes["scope_3"]) - shift, "f")
        # The grand total is untouched, so GH9's total-only conservation still holds.
        core_module.GHGLedgerCore.assert_conservation(tampered)
        check = core_module.GHGLedgerCore.scope_sum_check(tampered)
        self.assertFalse(check["valid"])
        self.assertFalse(check["scopes"]["scope_1"]["matches"])
        self.assertFalse(check["scopes"]["scope_3"]["matches"])
        self.assertTrue(check["grand_total"]["matches"])
        self.assertFalse(self.verify(tampered)["valid"])

    def test_SP4_tonnes_are_kg_over_1000_exactly(self):
        result = self.calculate(MIXED)
        check = core_module.GHGLedgerCore.scope_sum_check(result)
        self.assertEqual(check["tonnes"], {"checked": True, "matches": True,
                                           "mismatched": []})
        for t_key, kg_key in (("gross_scope_1", "scope_1"), ("gross_scope_3", "scope_3")):
            self.assertEqual(Decimal(result["esrs_e1"][t_key]) * 1000,
                             Decimal(result["scope_totals_kg_co2e"][kg_key]))
        drifted = deepcopy(result)
        drifted["esrs_e1"]["gross_scope_3"] = format(
            Decimal(drifted["esrs_e1"]["gross_scope_3"]) + Decimal("0.000001"), "f")
        check = core_module.GHGLedgerCore.scope_sum_check(drifted)
        self.assertFalse(check["valid"])
        self.assertIn("gross_scope_3", check["tonnes"]["mismatched"])
        self.assertIn("total_location_based_vs_scopes", check["tonnes"]["mismatched"])

    def test_SP5_market_based_partition(self):
        complete = core_module.GHGLedgerCore.scope_sum_check(self.calculate(MIXED))
        self.assertTrue(complete["market_based"]["checked"])
        self.assertTrue(complete["market_based"]["matches"])
        no_market = [dict(a) for a in MIXED]
        no_market[2].pop("market_factor")
        result = self.calculate(no_market)
        check = core_module.GHGLedgerCore.scope_sum_check(result)
        self.assertTrue(check["valid"], check)
        self.assertFalse(check["market_based"]["checked"])
        drifted = deepcopy(self.calculate(MIXED))
        drifted["grand_total"]["market_based_kg_co2e"] = format(
            Decimal(drifted["grand_total"]["market_based_kg_co2e"]) + Decimal("0.001"), "f")
        check = core_module.GHGLedgerCore.scope_sum_check(drifted)
        self.assertFalse(check["valid"])
        self.assertFalse(check["market_based"]["matches"])

    def test_SP6_indeterminate_lines_stay_outside_the_totals(self):
        bad = {"id": "mystery", "activity_type": "unknown_thing",
               "quantity": "1", "unit": "kg", "region": "US", "year": 2025}
        result = self.calculate(MIXED + [bad])
        self.assertEqual(result["grand_total"]["indeterminate_line_count"], 1)
        verdict = self.verify(result)
        self.assertTrue(verdict["valid"], verdict)
        counted = sum(row["line_count"]
                      for row in verdict["scope_sum_check"]["scopes"].values())
        self.assertEqual(counted, len(MIXED))

    def test_SP7_malformed_results_never_raise(self):
        result = self.calculate(MIXED)
        for broken in ({}, [], "x", {"line_items": "nope"},
                       {**deepcopy(result), "scope_totals_kg_co2e": {}},
                       {**deepcopy(result),
                        "line_items": [*result["line_items"], {"status": "determinate"}]}):
            check = core_module.GHGLedgerCore.scope_sum_check(broken)
            self.assertFalse(check["valid"])
            self.assertTrue(check["error"])
        odd = deepcopy(result)
        odd["line_items"][0]["classification"]["scope"] = "scope_4"
        check = core_module.GHGLedgerCore.scope_sum_check(odd)
        self.assertFalse(check["valid"])
        self.assertEqual(check["lines_outside_scopes"], [odd["line_items"][0]["id"]])

    def test_SP8_calculate_fails_loud_on_drift(self):
        broken = {"valid": False, "error": "forced"}
        with mock.patch.object(core_module.GHGLedgerCore, "scope_sum_check",
                               staticmethod(lambda result: broken)):
            with self.assertRaisesRegex(AssertionError, "GH10 scope-sum drift: forced"):
                self.core.calculate_inventory(MIXED, {})

    def test_SP9_calculate_output_shape_and_hash_unchanged(self):
        result = self.calculate(EXAMPLE_REQUEST["activities"])
        self.assertNotIn("scope_sum_check", result)
        self.assertEqual(result, self.calculate(EXAMPLE_REQUEST["activities"]))

    def test_SP10_citation_names_theorem_repo_commit_and_digests(self):
        proof = SCOPE_SUM_PROOF
        self.assertEqual(proof["statement_id"], "P10.InventoryPartition")
        self.assertEqual(proof["repo"], "jdhart81/viridis-research")
        self.assertRegex(proof["commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(proof["statement_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(proof["proof_sha256"], r"^[0-9a-f]{64}$")
        self.assertIn(proof["commit"], proof["url"])
        self.assertTrue(re.match(r"^https://github\.com/jdhart81/viridis-research/", proof["url"]))
        self.assertEqual(sorted(proof["axioms"]),
                         ["Classical.choice", "Quot.sound", "propext"])
        self.assertIn("emission factor", proof["does_not_cover"])


if __name__ == "__main__":
    unittest.main()
