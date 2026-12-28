"""QT12: unit_system read from the dimensions' own units when it is not stated.

U1 a stated unit_system is used exactly as before; the result is unchanged
   (no unit_system_basis key) and is never overridden by the units.
U2 without one, it is taken from the dimensions' explicit units only when
   all of them name the same pack unit system; geometry records
   unit_system_basis "dimension_units".
U3 mixed systems, or no unit-bearing dimension, fail as before.
U4 every quantity equals the same item with unit_system stated.
"""
import asyncio
import unittest
from copy import deepcopy

from src.core import build

SLAB = {"id": "slab-1", "assembly": "concrete_slab", "unit_system": "imperial",
        "dimensions": {"length": {"value": "20", "unit": "ft"},
                       "width": {"value": "30", "unit": "ft"},
                       "thickness": {"value": "4", "unit": "in"}}}
QTY = ("net_qty", "exact_qty", "purchase_qty", "unit", "material")


def run(items, options=None):
    core = build()
    return asyncio.run(core.process({"action": "calculate_takeoff", "items": items,
                                     "options": options or {}}))


def without_system(item):
    item = deepcopy(item)
    item.pop("unit_system")
    return item


def lines(response):
    return [{k: line.get(k) for k in QTY} for line in response["data"]["line_items"]]


class UnitSystemFromUnits(unittest.TestCase):
    def test_u1_stated_system_unchanged(self):
        out = run([deepcopy(SLAB)])
        self.assertEqual(out["status"], "ok", out)
        geometry = out["data"]["line_items"][0]["geometry"]
        self.assertEqual(geometry["unit_system"], "imperial")
        self.assertNotIn("unit_system_basis", geometry)

    def test_u1_stated_system_never_overridden(self):
        item = deepcopy(SLAB)
        item["unit_system"] = "SI"          # caller's own (odd) choice stands
        out = run([item])
        self.assertEqual(out["status"], "ok", out)
        geometry = out["data"]["line_items"][0]["geometry"]
        self.assertEqual(geometry["unit_system"], "SI")
        self.assertNotIn("unit_system_basis", geometry)

    def test_u2_u4_imperial_read_from_units(self):
        stated, inferred = run([deepcopy(SLAB)]), run([without_system(SLAB)])
        self.assertEqual(inferred["status"], "ok", inferred)
        geometry = inferred["data"]["line_items"][0]["geometry"]
        self.assertEqual(geometry["unit_system"], "imperial")
        self.assertEqual(geometry["unit_system_basis"], "dimension_units")
        self.assertEqual(lines(inferred), lines(stated))

    def test_u2_si_spellings_and_number_unit_strings(self):
        item = {"assembly": "concrete_slab",
                "dimensions": {"length": "6 metres", "width": {"value": "9", "unit": "m"},
                               "thickness": {"value": "100", "unit": "millimetres"}}}
        out = run([item])
        self.assertEqual(out["status"], "ok", out)
        geometry = out["data"]["line_items"][0]["geometry"]
        self.assertEqual(geometry["unit_system"], "SI")
        self.assertEqual(geometry["unit_system_basis"], "dimension_units")
        stated = deepcopy(item)
        stated["unit_system"] = "SI"
        self.assertEqual(lines(out), lines(run([stated])))

    def test_u2_dimension_units_mapping(self):
        item = {"assembly": "concrete_slab",
                "dimensions": {"length": "20", "width": "30", "thickness": "4"},
                "dimension_units": {"length": "ft", "width": "ft", "thickness": "in"}}
        out = run([item])
        self.assertEqual(out["status"], "ok", out)
        self.assertEqual(out["data"]["line_items"][0]["geometry"]["unit_system"], "imperial")

    def test_u3_mixed_systems_refused(self):
        item = without_system(SLAB)
        item["dimensions"]["thickness"] = {"value": "100", "unit": "mm"}
        out = run([item])
        self.assertEqual(out["status"], "error", out)
        self.assertIn("unit_system must be explicit", out["message"])

    def test_u3_no_units_refused(self):
        item = {"assembly": "concrete_slab",
                "dimensions": {"length": "20", "width": "30", "thickness": "4"}}
        out = run([item])
        self.assertEqual(out["status"], "error", out)
        self.assertIn("unit_system must be explicit", out["message"])

    def test_u2_options_system_still_wins(self):
        out = run([without_system(SLAB)], {"unit_system": "imperial"})
        geometry = out["data"]["line_items"][0]["geometry"]
        self.assertNotIn("unit_system_basis", geometry)


if __name__ == "__main__":
    unittest.main()
