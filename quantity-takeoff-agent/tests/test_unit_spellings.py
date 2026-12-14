"""QT10: common unit spellings are read losslessly; nothing ambiguous is guessed.

Invariants
  I1 an alias gives the exact same quantities as the pack's own unit key;
  I2 an alias works only inside its own conversion group (no cross-group read);
  I3 unknown or ambiguous units are still refused, naming the accepted units;
  I4 a count dimension accepts a count word or its own name as the unit, and
     still refuses a dimensional unit;
  I5 the material pack (and its hash) is unchanged.
"""
import asyncio
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import src.core as core_module  # noqa: E402
from src.core import MATERIAL_PACK_SHA256, PACK, build  # noqa: E402


def call(core, items):
    return asyncio.run(core.process({"action": "calculate_takeoff",
                                     "items": items, "options": {}}))


def dim(value, unit):
    return {"value": value, "unit": unit}


def slab(lu="ft", tu="in"):
    return {"id": "s", "assembly": "concrete_slab", "unit_system": "imperial",
            "dimensions": {"length": dim("20", lu), "width": dim("30", lu),
                           "thickness": dim("4", tu)}}


def paint(area_unit="ft2", coats=None):
    return {"id": "p", "assembly": "paint", "unit_system": "imperial",
            "dimensions": {"area": dim("400", area_unit),
                           "coats": coats if coats is not None else 2}}


def qty(response):
    assert response["status"] == "ok", response
    return [(l["material"], l["unit"], l["net_qty"], l.get("order_qty"))
            for l in response["data"]["line_items"]]


class UnitSpellings(unittest.TestCase):
    def setUp(self):
        self.core = build()

    def test_I1_length_aliases_match_pack_units(self):
        base = qty(call(self.core, [slab()]))
        for lu, tu in (("feet", "inches"), ("Foot", "inch"), ("FT", "in."),
                       ("ft.", "Inches")):
            self.assertEqual(qty(call(self.core, [slab(lu, tu)])), base, (lu, tu))
        metric = qty(call(self.core, [slab("m", "mm")]))
        self.assertEqual(qty(call(self.core, [slab("meters", "millimetres")])), metric)

    def test_I1_area_aliases_match_pack_units(self):
        base = qty(call(self.core, [paint("ft2")]))
        for unit in ("sqft", "sq ft", "Sq. Ft.", "square feet", "ft²", "ft^2", "SF"):
            self.assertEqual(qty(call(self.core, [paint(unit)])), base, unit)
        m2 = qty(call(self.core, [paint("m2")]))
        for unit in ("m²", "sqm", "square meters"):
            self.assertEqual(qty(call(self.core, [paint(unit)])), m2, unit)

    def test_I1_conversion_record_keeps_supplied_unit_and_names_pack_unit(self):
        text = repr(call(self.core, [paint("sq ft")])["data"])
        self.assertIn("'input_unit': 'sq ft'", text)
        self.assertIn("'pack_unit': 'ft2'", text)
        plain = repr(call(self.core, [paint("ft2")])["data"])
        self.assertNotIn("pack_unit", plain)

    def test_I2_alias_never_crosses_groups(self):
        response = call(self.core, [slab("sqft", "in")])
        self.assertEqual(response["status"], "error")
        self.assertIn("no bundled conversion", response["message"])
        response = call(self.core, [paint("feet")])
        self.assertEqual(response["status"], "error")

    def test_I3_unknown_and_ambiguous_units_still_refused(self):
        for unit in ("furlong", "ton", "'", "t"):
            response = call(self.core, [slab(unit, "in")])
            self.assertEqual(response["status"], "error", unit)
            self.assertIn("use one of", response["message"])
        self.assertIsNone(core_module._canonical_unit("ton", "mass_lb"))
        self.assertIsNone(core_module._canonical_unit("t", "mass_lb"))

    def test_I4_count_units(self):
        base = qty(call(self.core, [paint(coats=2)]))
        for unit in ("coats", "coat", "count", "each", "ea", "Coats", "unitless"):
            got = qty(call(self.core, [paint(coats={"value": 2, "unit": unit})]))
            self.assertEqual(got, base, unit)
        for unit in ("ft", "gallon", "layers"):
            response = call(self.core, [paint(coats={"value": 2, "unit": unit})])
            self.assertEqual(response["status"], "error", unit)
            self.assertIn("unitless", response["message"])
            self.assertIn('"unit": "count"', response["message"])

    def test_I5_pack_unchanged(self):
        path = next((ROOT / "data").glob("material_pack.v*.json"))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                         MATERIAL_PACK_SHA256)
        for group, aliases in core_module.UNIT_ALIASES.items():
            for key in aliases:
                self.assertIn(key, PACK["unit_conversions"][group], (group, key))


if __name__ == "__main__":
    unittest.main()
