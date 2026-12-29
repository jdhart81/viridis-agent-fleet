"""QT17: a dimension's unit sent beside it ("length_unit"), and unit
spellings written with underscores ("sq_ft").

B1 "length": 20, "length_unit": "ft" computes exactly as
   "length": {"value": 20, "unit": "ft"} (same quantities), unit_system is
   read from the unit (QT12), and dimension_names_read records the name.
B2 an SI sibling unit ("thickness_unit": "mm") is read the same way.
B3 a sibling unit that disagrees with a unit inside the value, or with
   dimension_units, is refused; nothing is picked.
B4 a sibling unit that names no pack unit, or a sibling whose base was not
   sent, is left exactly as sent (fails as before).
B5 "sq_ft", "square_feet", "cubic_yards" read as "sq ft", "square feet",
   "cubic yards": same quantities as the spaced spelling.
B6 a call with no sibling unit and no underscore spelling is unchanged
   (no dimension_names_read key).
"""
import asyncio
import unittest

from src.core import build

QTY = ("net_qty", "exact_qty", "purchase_qty", "unit", "material")


def run(items, options=None):
    return asyncio.run(build().process({"action": "calculate_takeoff",
                                        "items": items, "options": options or {}}))


def lines(response):
    return [{k: line.get(k) for k in QTY} for line in response["data"]["line_items"]]


SLAB = {"assembly": "concrete_slab",
        "dimensions": {"length": {"value": "20", "unit": "ft"},
                       "width": {"value": "30", "unit": "ft"},
                       "thickness": {"value": "4", "unit": "in"}}}


class UnitSiblingNames(unittest.TestCase):
    def test_b1_sibling_unit_equals_value_unit(self):
        out = run([{"assembly": "concrete_slab",
                    "dimensions": {"length": 20, "length_unit": "ft",
                                   "width": "30", "width_unit": "ft",
                                   "thickness": 4, "thickness_unit": "in"}}])
        self.assertEqual(out["status"], "ok", out)
        self.assertEqual(lines(out), lines(run([SLAB])))
        geometry = out["data"]["line_items"][0].get("geometry") or {}
        found = [li.get("geometry", {}) for li in out["data"]["line_items"]]
        self.assertTrue(any(g.get("unit_system") == "imperial" for g in found), found)
        names = {}
        for g in found:
            names.update(g.get("dimension_names_read") or {})
        self.assertEqual(names.get("length_unit"), "length", found)
        self.assertEqual(names.get("thickness_unit"), "thickness", found)
        del geometry

    def test_b2_si_sibling_unit(self):
        out = run([{"assembly": "concrete_slab",
                    "dimensions": {"length": 6, "length_unit": "m",
                                   "width": 9, "width_unit": "m",
                                   "thickness": 100, "thickness_unit": "mm"}}])
        stated = run([{"assembly": "concrete_slab",
                       "dimensions": {"length": {"value": 6, "unit": "m"},
                                      "width": {"value": 9, "unit": "m"},
                                      "thickness": {"value": 100, "unit": "mm"}}}])
        self.assertEqual(out["status"], "ok", out)
        self.assertEqual(lines(out), lines(stated))

    def test_b3_disagreeing_units_refused(self):
        out = run([{"assembly": "cabinets",
                    "dimensions": {"length": {"value": 20, "unit": "m"},
                                   "length_unit": "ft"}}])
        self.assertEqual(out["status"], "error", out)
        self.assertIn("send one unit", str(out))
        out = run([{"assembly": "cabinets", "unit_system": "imperial",
                    "dimensions": {"length": 20, "length_unit": "ft"},
                    "dimension_units": {"length": "m"}}])
        self.assertEqual(out["status"], "error", out)
        self.assertIn("send one unit", str(out))

    def test_b3_agreeing_inner_unit_computes(self):
        out = run([{"assembly": "cabinets",
                    "dimensions": {"length": {"value": 20, "unit": "ft"},
                                   "length_unit": "feet"}}])
        self.assertEqual(out["status"], "ok", out)
        self.assertEqual(lines(out), lines(run([{"assembly": "cabinets",
            "dimensions": {"length": {"value": 20, "unit": "ft"}}}])))

    def test_b4_unreadable_sibling_left_as_sent(self):
        out = run([{"assembly": "cabinets",
                    "dimensions": {"length": 20, "length_unit": "cubits"}}])
        self.assertNotEqual(out["status"], "ok", out)
        out = run([{"assembly": "cabinets",
                    "dimensions": {"width_unit": "ft", "length": 20}}])
        self.assertNotEqual(out["status"], "ok", out)

    def test_b5_underscore_spellings(self):
        for spelled, spaced in (("sq_ft", "sq ft"), ("square_feet", "square feet")):
            a = run([{"assembly": "flooring", "unit_system": "imperial",
                      "dimensions": {"area": {"value": 500, "unit": spelled}}}])
            b = run([{"assembly": "flooring", "unit_system": "imperial",
                      "dimensions": {"area": {"value": 500, "unit": spaced}}}])
            self.assertEqual(a["status"], "ok", a)
            self.assertEqual(lines(a), lines(b))
        from src.core import _canonical_unit
        self.assertEqual(_canonical_unit("cubic_yards", "volume_ft3"),
                         _canonical_unit("cubic yards", "volume_ft3"))
        self.assertIsNone(_canonical_unit("cubits", "length_ft"))

    def test_b6_unchanged_without_sibling(self):
        out = run([SLAB])
        self.assertEqual(out["status"], "ok", out)
        for li in out["data"]["line_items"]:
            self.assertNotIn("dimension_names_read", li.get("geometry", {}))


if __name__ == "__main__":
    unittest.main()
