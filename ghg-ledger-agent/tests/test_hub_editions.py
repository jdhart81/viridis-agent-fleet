"""HE1-HE4: each activity year uses the EPA Emission Factors Hub of that year.

HE1 US fuels, travel and landfilled waste compute for 2023, 2024 and 2025, each
    from that year's edition, with that edition named as the source.
HE2 The expected kg CO2e are worked out here from EPA's printed values and the
    AR6 GWPs, not read back from the pack.
HE3 Off-road fuel needs the kind of equipment, as EPA's Table 5 does. The old
    words "nonroad" and "nonroad_four_stroke" gave the Ships and Boats rows for
    every machine, so they now return the list of kinds and no number.
HE4 A fuel name is read as a type only when it can mean one thing.
"""
import sys
import unittest
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from test_core import GHGLedgerInvariants, PACK, build                      # noqa: E402

AIR = {"short": ("207", "0.0064", "0.0066"), "medium": ("129", "0.0006", "0.0041"),
       "long": ("163", "0.0006", "0.0052")}
# printed value: grams CO2, CH4, N2O per unit (EPA Tables 1, 2 and 10)
FUELS = {("stationary_combustion_natural_gas", "mmbtu", ""): ("53060", "1.0", "0.10"),
         ("stationary_combustion_diesel", "gallon_us", ""): ("10210", "0.41", "0.08"),
         ("stationary_combustion_propane", "gallon_us", ""): ("5720", "0.27", "0.05"),
         ("mobile_combustion_diesel", "gallon_us", "on_road"): ("10210", "0", "0"),
         ("mobile_combustion_gasoline", "gallon_us", "on_road"): ("8780", "0", "0")}
BY_YEAR = {
    2023: {"car": ("313", "0.008", "0.007"), "rail": ("113", "0.0092", "0.0026"),
           "bus": ("55", "0.0063", "0.0011"), "waste": "520"},
    2024: {"car": ("306", "0.009", "0.006"), "rail": ("113", "0.0092", "0.0026"),
           "bus": ("71", "0.005", "0.0021"), "waste": "580"},
    2025: {"car": ("297", "0.0059", "0.0053"), "rail": ("96", "0.0080", "0.0020"),
           "bus": ("66", "0.0046", "0.0019"), "waste": "580"}}


def kg(grams, quantity=1000):
    co2, ch4, n2o = map(Decimal, grams)
    total = (co2 + ch4 * Decimal("29.8") + n2o * 273) * quantity / 1000
    return total.quantize(Decimal("0.001"), ROUND_HALF_UP)


class HubEditions(unittest.TestCase):
    calculate = GHGLedgerInvariants.calculate

    def setUp(self):
        self.core = build()

    def one(self, year, activity_type, unit, **extra):
        result = self.calculate([{"id": "x", "activity_type": activity_type, "quantity": "1000",
                                  "unit": unit, "region": "US", "year": year, **extra}])
        self.assertEqual(result["inventory_status"], "complete_for_supplied_activities",
                         (year, activity_type, result["indeterminate"]))
        line = result["line_items"][0]
        self.assertEqual(line["factor"]["year"], year)
        self.assertEqual(line["factor"]["source_id"], f"epa-ghg-factor-hub-{year}")
        self.assertNotIn("factor_vintage", line)
        self.assertTrue(self.core.verify_result(result)["valid"])
        return Decimal(line["kg_co2e"]), line

    def test_he1_he2_every_year_matches_epas_printed_values(self):
        for year, table in BY_YEAR.items():
            for (kind, unit, vehicle), grams in FUELS.items():
                extra = {"mobile_source_class": vehicle} if vehicle else {}
                self.assertEqual(self.one(year, kind, unit, **extra)[0], kg(grams), (year, kind))
            for haul, grams in AIR.items():
                got = self.one(year, "business_travel_air", "passenger_mile", flight_haul=haul)[0]
                self.assertEqual(got, kg(grams), (year, haul))
            for kind, unit, key in (("business_travel_passenger_car", "vehicle_mile", "car"),
                                    ("business_travel_rail", "passenger_mile", "rail"),
                                    ("business_travel_bus", "passenger_mile", "bus")):
                self.assertEqual(self.one(year, kind, unit)[0], kg(table[key]), (year, kind))
            self.assertEqual(self.one(year, "waste_landfilled_mixed_msw", "short_ton")[0],
                             Decimal(table["waste"]) * 1000)

    def test_he3_offroad_equipment_by_kind(self):
        # grams CH4, N2O per gallon as printed in Table 5: (gasoline 4 stroke, diesel)
        table = {
            2025: {"ships_boats": ("2.27", "0.01", "6.51", "0.17"),
                   "agricultural": ("1.93", "1.20", "1.26", "1.07"),
                   "construction_mining": ("2.86", "1.48", "1.01", "0.94"),
                   "lawn_garden": ("3.02", "1.50", "0.67", "0.49"),
                   "industrial_commercial": ("2.81", "1.57", "0.43", "0.62"),
                   "recreational": ("2.74", "1.49", "0.73", "0.66")},
            2024: {"ships_boats": ("2.26", "0.01", "6.41", "0.17"),
                   "agricultural": ("1.94", "1.21", "1.27", "1.07"),
                   "construction_mining": ("2.85", "1.47", "1.01", "0.94"),
                   "lawn_garden": ("3.00", "1.49", "0.66", "0.49"),
                   "industrial_commercial": ("2.74", "1.54", "0.42", "0.60"),
                   "recreational": ("2.72", "1.48", "0.73", "0.66")},
            2023: {"ships_boats": ("2.25", "0.01", "6.41", "0.17"),
                   "agricultural": ("1.93", "1.20", "1.27", "1.07"),
                   "construction_mining": ("2.85", "1.47", "1.01", "0.94"),
                   "lawn_garden": ("2.99", "1.49", "0.67", "0.49"),
                   "industrial_commercial": ("2.74", "1.54", "0.41", "0.60"),
                   "recreational": ("2.87", "1.50", "0.73", "0.66")}}
        for year, kinds in table.items():
            for kind, (gc, gn, dc, dn) in kinds.items():
                got = self.one(year, "mobile_combustion_gasoline", "gallon_us", mobile_source_class=kind)[0]
                self.assertEqual(got, kg(("8780", gc, gn)), (year, kind, "gasoline"))
                got = self.one(year, "mobile_combustion_diesel", "gallon_us", mobile_source_class=kind)[0]
                self.assertEqual(got, kg(("10210", dc, dn)), (year, kind, "diesel"))
        for old in ("nonroad", "nonroad_four_stroke", None):
            result = self.calculate([{"activity_type": "mobile_combustion_diesel", "quantity": "1",
                                      "unit": "gallon_us", "region": "US", "year": 2025,
                                      "mobile_source_class": old}])
            self.assertEqual(result["inventory_status"], "indeterminate")
            for kind in ("on_road", *table[2025]):
                self.assertIn(f"mobile_source_class='{kind}'", result["indeterminate"][0]["reason"])

    def test_he5_factor_pack_lookup_teaches_the_retry(self):
        listed = self.core.list_factor_packs()["region_years"]
        for region, years in listed.items():
            for year in years:
                self.assertTrue(self.core.get_factor_pack(region, year)["factors"])
        self.assertEqual(listed["US-CAMX"], [2023])
        for region, year, said in (("US-CAMX", 2025, "retry with year=2023"),
                                   ("UK", 2024, "UK is bundled for 2025"),
                                   ("California", 2025, "bundled regions: ")):
            with self.assertRaises(Exception) as caught:
                self.core.get_factor_pack(region, year)
            self.assertIn(said, str(caught.exception))
            self.assertNotIn("retry with year=2025", str(caught.exception))

    def test_he1_every_factor_names_a_listed_source(self):
        listed = {source["id"] for source in PACK["sources"]}
        for key, factor in PACK["factors"].items():
            self.assertLessEqual({factor["source_id"], *factor["source_ids"]}, listed, key)
            if key.startswith("epa_20"):
                self.assertIn(str(factor["year"]), key)

    def test_he4_plain_fuel_names(self):
        for name, unit, target in (("natural gas", "therms", "stationary_combustion_natural_gas"),
                                   ("Propane", "gallons", "stationary_combustion_propane"),
                                   ("heating oil", "gallons", "stationary_combustion_diesel")):
            total, line = self.one(2024, name, unit)
            self.assertEqual(total, self.one(2024, target, unit)[0])
            self.assertEqual(line["activity_type"], target)
            self.assertIn(target, str(line["input_read_as"]))
        for name in ("diesel", "gas", "fuel", "gasoline"):
            result = self.calculate([{"activity_type": name, "quantity": "1", "unit": "gallon",
                                      "region": "US", "year": 2024}])
            self.assertEqual(result["inventory_status"], "indeterminate", name)


if __name__ == "__main__":
    unittest.main()
