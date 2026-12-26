"""QT16: dimensions named with their unit as a suffix, and a unit_system
refusal that names what is missing.

S1 "length_ft": 20 computes exactly as "length": {"value": 20, "unit": "ft"}
   (same quantities), and geometry records dimension_names_read.
S2 an SI suffix ("_m", "_mm") is read the same way and unit_system is then
   read from the units (QT12).
S3 a multi-word suffix with underscores ("area_sq_ft") is read as its unit.
S4 the same dimension sent both ways, or a mapped unit that disagrees, is
   refused; nothing is picked.
S5 a suffix that is not a pack unit, or a base that is not a pack dimension,
   is left exactly as sent (fails as before).
S6 with no unit anywhere, the unit_system refusal names the unitless
   dimensions and shows a {value, unit} example; field and constraint are
   unchanged.
S7 unit_system is read case-insensitively ("Imperial", "Metric"); other
   words are still refused.
S9 optional dimensions are read too: a suffixed optional dimension
   (opening_width_ft, stock_length_ft, box_coverage_sq_ft) changes the
   result exactly as its {value, unit} form does; it is never dropped.
S8 a call without suffixed names has no dimension_names_read key (results
   for existing callers are unchanged).
"""
import asyncio
import unittest

from src.core import build

QTY = ("net_qty", "exact_qty", "purchase_qty", "unit", "material")
STATED = {"assembly": "concrete_slab",
          "dimensions": {"length": {"value": "20", "unit": "ft"},
                         "width": {"value": "30", "unit": "ft"},
                         "thickness": {"value": "4", "unit": "in"}}}


def run(items, options=None):
    return asyncio.run(build().process({"action": "calculate_takeoff",
                                        "items": items, "options": options or {}}))


def lines(response):
    return [{k: line.get(k) for k in QTY} for line in response["data"]["line_items"]]


class UnitSuffixedNames(unittest.TestCase):
    def test_s1_imperial_suffixes_equal_value_unit(self):
        out = run([{"assembly": "concrete_slab",
                    "dimensions": {"length_ft": 20, "width_ft": "30", "thickness_in": 4}}])
        self.assertEqual(out["status"], "ok", out)
        self.assertEqual(out["data"]["takeoff_status"], "complete_for_supplied_items", out)
        self.assertEqual(lines(out), lines(run([STATED])))
        geometry = out["data"]["line_items"][0]["geometry"]
        self.assertEqual(geometry["unit_system"], "imperial")
        self.assertEqual(geometry["dimension_names_read"],
                         {"length_ft": "length", "width_ft": "width",
                          "thickness_in": "thickness"})

    def test_s2_si_suffixes(self):
        out = run([{"assembly": "concrete_slab",
                    "dimensions": {"length_m": 6, "width_m": 9, "thickness_mm": 100}}])
        self.assertEqual(out["status"], "ok", out)
        stated = {"assembly": "concrete_slab", "unit_system": "SI",
                  "dimensions": {"length": {"value": 6, "unit": "m"},
                                 "width": {"value": 9, "unit": "m"},
                                 "thickness": {"value": 100, "unit": "mm"}}}
        self.assertEqual(lines(out), lines(run([stated])))
        self.assertEqual(out["data"]["line_items"][0]["geometry"]["unit_system"], "SI")

    def test_s3_underscored_multiword_suffix(self):
        names = {"assembly": "drywall", "dimensions": {"area_sq_ft": 500}}
        stated = {"assembly": "drywall",
                  "dimensions": {"area": {"value": 500, "unit": "ft2"}}}
        a, b = run([names]), run([stated])
        self.assertEqual(a["status"], b["status"], (a, b))
        if b["status"] == "ok" and b["data"]["line_items"]:
            self.assertEqual(lines(a), lines(b))
            self.assertEqual(a["data"]["line_items"][0]["geometry"]
                             ["dimension_names_read"], {"area_sq_ft": "area"})

    def test_s4_sent_twice_refused(self):
        out = run([{"assembly": "concrete_slab", "unit_system": "imperial",
                    "dimensions": {"length": {"value": 20, "unit": "ft"},
                                   "length_ft": 21, "width_ft": 30,
                                   "thickness_in": 4}}])
        self.assertEqual(out["status"], "error", out)
        self.assertIn("sent twice", out["message"])

    def test_s4_mapped_unit_disagrees_refused(self):
        out = run([{"assembly": "concrete_slab",
                    "dimension_units": {"length": "m"},
                    "dimensions": {"length_ft": 20, "width_ft": 30,
                                   "thickness_in": 4}}])
        self.assertEqual(out["status"], "error", out)
        self.assertIn("send one unit", out["message"])

    def test_s5_unknown_suffix_or_base_left_as_sent(self):
        out = run([{"assembly": "concrete_slab", "unit_system": "imperial",
                    "dimensions": {"length_cubits": 20, "width_ft": 30,
                                   "thickness_in": 4}}])
        self.assertNotEqual(out.get("data", {}).get("takeoff_status"), "complete_for_supplied_items", out)
        out = run([{"assembly": "concrete_slab", "unit_system": "imperial",
                    "dimensions": {"girth_ft": 20, "width_ft": 30,
                                   "thickness_in": 4}}])
        self.assertNotEqual(out.get("data", {}).get("takeoff_status"), "complete_for_supplied_items", out)

    def test_s6_unitless_refusal_names_dimensions(self):
        out = run([{"assembly": "concrete_slab",
                    "dimensions": {"length": 20, "width": 30, "thickness": 4}}])
        self.assertEqual(out["status"], "error", out)
        self.assertEqual(out["field"], "unit_system")
        self.assertEqual(out["constraint"], "imperial|SI")
        self.assertIn("unit_system must be explicit", out["message"])
        self.assertIn("length, width, thickness", out["message"])
        self.assertIn('"unit": "ft"', out["message"])

    def test_s7_case_insensitive_system(self):
        for spelled in ("Imperial", " IMPERIAL ", "Metric", "Si"):
            item = dict(STATED, unit_system=spelled)
            out = run([item])
            self.assertEqual(out["status"], "ok", (spelled, out))
        out = run([dict(STATED, unit_system="customary-ish")])
        self.assertEqual(out["status"], "error", out)
        self.assertEqual(out["field"], "unit_system")

    def test_s8_existing_callers_unchanged(self):
        out = run([dict(STATED, unit_system="imperial")])
        geometry = out["data"]["line_items"][0]["geometry"]
        self.assertNotIn("dimension_names_read", geometry)

    def test_s9_optional_dimensions_read(self):
        cases = [
            ("cabinets", {"length_ft": 20, "opening_width_ft": 5},
             {"length": {"value": 20, "unit": "ft"},
              "opening_width": {"value": 5, "unit": "ft"}}),
            ("trim", {"length_ft": 100, "opening_width_ft": 6, "stock_length_ft": 16},
             {"length": {"value": 100, "unit": "ft"},
              "opening_width": {"value": 6, "unit": "ft"},
              "stock_length": {"value": 16, "unit": "ft"}}),
            ("flooring", {"area_sq_ft": 500, "box_coverage_sq_ft": 20},
             {"area": {"value": 500, "unit": "ft2"},
              "box_coverage": {"value": 20, "unit": "ft2"}}),
        ]
        for assembly, suffixed, stated in cases:
            a = run([{"assembly": assembly, "dimensions": suffixed}])
            b = run([{"assembly": assembly, "dimensions": stated}])
            self.assertEqual(b["status"], "ok", (assembly, b))
            self.assertEqual(a["status"], "ok", (assembly, a))
            self.assertEqual(a["data"]["grand_rollup"]["totals_by_unit"],
                             b["data"]["grand_rollup"]["totals_by_unit"], assembly)
            self.assertEqual(lines(a), lines(b), assembly)
        cab = run([{"assembly": "cabinets",
                    "dimensions": {"length_ft": 20, "opening_width_ft": 5}}])
        self.assertEqual(cab["data"]["grand_rollup"]["totals_by_unit"]["lf"]["net_qty"],
                         "15.000")


if __name__ == "__main__":
    unittest.main()
