"""QT11: a dimension written as one "<number> <unit>" string is read losslessly.

Scorecard 2026-12-16: quantity-takeoff refused outside calls with
`invalid:length:text` (2 today, 1 on 12-14): a dimension sent as "20 ft"
instead of {"value": "20", "unit": "ft"}.

Invariants
  N1 "20 ft", "30 feet", "4in" and {"value": "20 ft"} give exactly the same
     quantities as the {value, unit} form;
  N2 the embedded unit must belong to the dimension's own conversion group
     ("200 ft" for an area is still refused);
  N3 a unit given beside the string (entry unit or dimension_units) must name
     the same pack unit, otherwise the call is refused naming both;
  N4 no unit, quote marks (20') and compound lengths ("20 ft 6 in") are
     refused exactly as before;
  N5 a plain number with dimension_units still works unchanged;
  N6 verify_result passes on a result computed from string dimensions.
"""
import asyncio
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from src.core import build  # noqa: E402


def call(core, items):
    return asyncio.run(core.process({"action": "calculate_takeoff",
                                     "items": items, "options": {}}))


def slab(length, width, thickness, **extra):
    return {"id": "s", "assembly": "concrete_slab", "unit_system": "imperial",
            "dimensions": {"length": length, "width": width,
                           "thickness": thickness}, **extra}


def qty(response):
    assert response["status"] == "ok", response
    return [(l["material"], l["unit"], l["net_qty"], l.get("order_qty"))
            for l in response["data"]["line_items"]]


D = lambda v, u: {"value": v, "unit": u}  # noqa: E731


class NumberUnitStrings(unittest.TestCase):
    def setUp(self):
        self.core = build()
        self.base = qty(call(self.core, [slab(D("20", "ft"), D("30", "ft"), D("4", "in"))]))

    def test_n1_string_forms_match_value_unit(self):
        for length, width, thickness in (
                ("20 ft", "30 ft", "4 in"),
                ("20ft", "30 feet", "4in"),
                ({"value": "20 ft"}, D("30", "ft"), {"value": "4 inches"}),
                ("  20 FT ", "30 Ft", "4 In")):
            with self.subTest(length=length):
                self.assertEqual(qty(call(self.core, [slab(length, width, thickness)])),
                                 self.base)
        metric = qty(call(self.core, [slab("6 m", "9 m", "100 mm")]))
        self.assertEqual(metric, qty(call(self.core, [slab(D("6", "m"), D("9", "m"),
                                                           D("100", "mm"))])))

    def test_n2_unit_from_another_group_refused(self):
        item = {"id": "p", "assembly": "paint", "unit_system": "imperial",
                "dimensions": {"area": "400 ft", "coats": 2}}
        r = call(self.core, [item])
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["field"], "area")

    def test_n3_conflicting_units_refused(self):
        r = call(self.core, [slab({"value": "20 m", "unit": "ft"}, D("30", "ft"), D("4", "in"))])
        self.assertEqual(r["status"], "error")
        self.assertIn("two different units", r["message"])
        r = call(self.core, [slab("20 m", "30", "4", dimension_units={
            "length": "ft", "width": "ft", "thickness": "in"})])
        self.assertEqual(r["status"], "error")
        self.assertIn("two different units", r["message"])
        r = call(self.core, [slab({"value": "20 m"}, "30 ft", "4 in",
                                  dimension_units={"length": "ft"})])
        self.assertEqual(r["status"], "error")          # object form cannot bypass N3
        self.assertIn("two different units", r["message"])
        agree = call(self.core, [slab({"value": "20 feet"}, "30 ft", "4 in",
                                      dimension_units={"length": "ft"})])
        self.assertEqual(qty(agree), self.base)
        same = call(self.core, [slab("20 feet", "30", "4", dimension_units={
            "length": "ft", "width": "ft", "thickness": "in"})])
        self.assertEqual(qty(same), self.base)

    def test_n4_unreadable_strings_refused_as_before(self):
        for bad in ("20", "20'", '20"', "20 ft 6 in", "twenty ft", "20 parsecs", "-"):
            with self.subTest(bad=bad):
                r = call(self.core, [slab(bad, D("30", "ft"), D("4", "in"))])
                self.assertEqual(r["status"], "error", r)
                self.assertEqual(r["field"], "length")
        r = call(self.core, [slab("-20 ft", D("30", "ft"), D("4", "in"))])
        self.assertEqual(r["status"], "error")
        self.assertIn("> 0", r["message"])

    def test_n5_plain_number_with_dimension_units_unchanged(self):
        r = call(self.core, [slab("20", "30", "4", dimension_units={
            "length": "ft", "width": "ft", "thickness": "in"})])
        self.assertEqual(qty(r), self.base)

    def test_n6_verify_result_passes(self):
        r = call(self.core, [slab("20 ft", "30 ft", "4 in")])
        v = asyncio.run(self.core.process({"action": "verify_result", "result": r["data"]}))
        self.assertEqual(v["status"], "ok", v)
        self.assertTrue(v["data"].get("valid", v["data"].get("verified")), v["data"])


if __name__ == "__main__":
    unittest.main()
