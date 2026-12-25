"""HE1-HE4: each activity year uses the EPA Emission Factors Hub of that year.

HE1 US fuels, travel and landfilled waste compute for 2023, 2024 and 2025, each
    from that year's edition, with that edition named as the source.
HE2 The expected kg CO2e are worked out here from EPA's printed values and the
    AR6 GWPs, not read back from the pack.
HE3 Non-road equipment stays 2025 only: the older editions' row labels could
    not be read with certainty, so no value is guessed.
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

    def test_he3_nonroad_is_not_guessed_for_older_years(self):
        for kind, cls in (("mobile_combustion_diesel", "nonroad"),
                          ("mobile_combustion_gasoline", "nonroad_four_stroke")):
            for year in (2023, 2024):
                result = self.calculate([{"activity_type": kind, "quantity": "1", "unit": "gallon_us",
                                          "region": "US", "year": year, "mobile_source_class": cls}])
                self.assertEqual(result["inventory_status"], "indeterminate", (kind, year))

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
