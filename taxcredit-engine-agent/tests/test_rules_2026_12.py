"""TC10-TC13: the December 2026 rule check."""

import unittest

from src.core import (CONDITIONAL_FACTS, EXAMPLE_REQUEST, FACT_HELP, REQUIRED_FACTS,
                      RULES)
from tests.test_core import component, electricity, h2, run

INVEST = {"qualified_investment_usd": "1000000", "claimed_45y": False,
          "domestic_content_met": False, "energy_community": False,
          "low_income_bonus_percentage_points": "0",
          "low_income_allocation_received": False,
          "low_income_allocation_ratio_percent": "0"}
CAPTURE = {"tax_year": 2026, "tax_year_begin_date": "2026-01-01",
           "metric_tons": "20000", "facility_type": "other_industrial_facility",
           "disposal_path": "secure_storage", "pwa_met": True,
           "construction_begin_date": "2024-01-01",
           "placed_in_service_date": "2025-12-01",
           "captured_and_disposed_in_us": True, "specified_foreign_entity": False,
           "foreign_influenced_entity": False,
           "tax_exempt_bond_financing_percent": "0"}


def calc(credit, facts):
    out = run({"action": "calculate", "credit": credit, "facts": facts})
    assert out["status"] == "ok", out
    return out["data"]


def failed(data):
    return {f["id"] for f in data["eligibility_flags"] if f["status"] == "fail"}


class December2026(unittest.TestCase):
    def test_tc10_45q_foreign_entity(self):
        self.assertEqual(calc("45Q", CAPTURE)["credit_amount_usd"], "1700000.00")
        for field in ("specified_foreign_entity", "foreign_influenced_entity"):
            data = calc("45Q", {**CAPTURE, field: True})
            self.assertEqual((failed(data), data["credit_amount_usd"]),
                             ({"45Q-ENTITY"}, "0.00"))
            missing = {k: v for k, v in CAPTURE.items() if k != field}
            self.assertEqual(calc("45Q", missing)["calculation_status"], "indeterminate")
        # a tax year that began on or before 2025-07-04 is not covered by the bar
        early = calc("45Q", {**CAPTURE, "tax_year": 2025,
                             "tax_year_begin_date": "2025-01-01",
                             "placed_in_service_date": "2025-06-01",
                             "specified_foreign_entity": True})
        self.assertEqual(early["calculation_status"], "eligible")

    def test_tc11_in_service_year(self):
        late = {"placed_in_service_date": "2027-01-01"}
        self.assertEqual(failed(calc("45Q", {**CAPTURE, **late})), {"45Q-IN-SERVICE"})
        y = electricity(kwh="1000", disposition="sold_to_unrelated_person",
                        claimed_conflicting_credit=False, **late)
        self.assertEqual(failed(calc("45Y", y)), {"45Y-IN-SERVICE"})
        for day in ("2027-01-01", "2025-12-31"):
            e = electricity(**INVEST, placed_in_service_date=day)
            data = calc("48E", e)
            self.assertEqual(data["credit_amount_usd"], "300000.00")
            self.assertTrue(any(day in a and "outside" in a for a in data["assumptions"]))
        self.assertEqual(calc("48E", electricity(**INVEST))["assumptions"], [])
        leap = electricity(**INVEST, tax_year=2028, tax_year_begin_date="2028-02-29",
                           placed_in_service_date="2029-02-28")
        self.assertFalse(any("outside" in a for a in calc("48E", leap)["assumptions"]))

    def test_48e_future_years_and_wind_solar_end(self):
        def project(tech, start, placed, year):
            return calc("48E", electricity(
                **INVEST, technology=tech, construction_begin_date=start,
                placed_in_service_date=placed, tax_year=year,
                tax_year_begin_date=f"{year}-01-01"))
        self.assertEqual(project("storage", "2027-03-01", "2028-06-01", 2028)
                         ["credit_amount_usd"], "300000.00")
        self.assertEqual(project("solar", "2026-07-04", "2028-06-01", 2028)
                         ["calculation_status"], "eligible")
        self.assertEqual(project("solar", "2026-07-05", "2027-12-31", 2027)
                         ["calculation_status"], "eligible")
        self.assertEqual(failed(project("solar", "2026-07-05", "2028-01-01", 2028)),
                         {"48E-WIND-SOLAR-TERM"})
        self.assertTrue(project("storage", "2027-03-01", "2028-06-01", 2028)["assumptions"])
        for year in (2024, 2034):
            out = run({"action": "calculate", "credit": "48E", "facts": electricity(
                **INVEST, tax_year=year)})
            self.assertEqual(out["status"], "error")

    def test_tc12_fuel_cells(self):
        facts = {**INVEST, "domestic_content_met": True, "energy_community": True,
                 "technology": "fuel cell", "pwa_met": False,
                 "lifecycle_emissions_g_co2e_per_kwh": "400",
                 "placed_in_service_date": "2026-09-01"}
        new = calc("48E", electricity(**{**facts, "construction_begin_date": "2026-01-01"}))
        self.assertEqual((new["calculation_status"], new["rate"]["percentage"],
                          new["credit_amount_usd"]), ("eligible", "30", "300000.00"))
        old = calc("48E", electricity(**{**facts, "construction_begin_date": "2025-12-31"}))
        self.assertEqual(failed(old), {"48E-EMISSIONS"})

    def test_tc13_required_facts_are_listed_and_exact(self):
        full = {"45Q": CAPTURE, "45V": h2(), "48E": EXAMPLE_REQUEST["facts"],
                "45Y": electricity(kwh="1", disposition="sold_to_unrelated_person",
                                   claimed_conflicting_credit=False),
                "45X": component()}
        for credit in RULES["rule_packs"]:
            pack = run({"action": "get_rule_pack", "credit": credit})["data"]
            self.assertEqual(list(pack["required_facts"]), REQUIRED_FACTS[credit])
            facts = {k: v for k, v in full[credit].items()
                     if k in REQUIRED_FACTS[credit] or k in CONDITIONAL_FACTS.get(credit, {})}
            self.assertEqual(calc(credit, facts)["calculation_status"], "eligible", credit)
            for name in REQUIRED_FACTS[credit]:
                less = {k: v for k, v in facts.items() if k != name}
                self.assertEqual(calc(credit, less)["calculation_status"],
                                 "indeterminate", (credit, name))
        used = {f for v in REQUIRED_FACTS.values() for f in v}
        used |= {f for v in CONDITIONAL_FACTS.values() for f in v}
        self.assertEqual(used, set(FACT_HELP))

    def test_45y_2026_rate_is_the_published_one(self):
        rate = RULES["rule_packs"]["45Y"]["rates_usd_per_kwh"]["2026"]
        self.assertEqual(rate, {"base": "0.006", "increased": "0.031", "derived": False})
        self.assertIn("irs-45y-2026", RULES["rule_packs"]["45Y"]["source_ids"])


if __name__ == "__main__":
    unittest.main()
