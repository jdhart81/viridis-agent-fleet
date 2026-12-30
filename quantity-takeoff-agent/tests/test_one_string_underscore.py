"""QT17a: underscore unit spellings inside the one-string form.

U1 "500 sq_ft" computes exactly as "500 sq ft" and as {value 500, unit "sq ft"}.
U2 "3 cubic_yards"-style multiword units split like their spaced spelling.
U3 an underscore spelling that names no pack unit ("20 foo_bar") still fails.
U4 a unit from another group ("500 cubic_yards" for an area) still fails.
"""
import asyncio
import unittest

from src.core import build, _split_number_unit

QTY = ("net_qty", "exact_qty", "purchase_qty", "unit", "material")


def run(items):
    return asyncio.run(build().process({"action": "calculate_takeoff",
                                        "items": items, "options": {}}))


def lines(r):
    return [{k: li.get(k) for k in QTY} for li in r["data"]["line_items"]]


def floor(area):
    return [{"assembly": "flooring", "unit_system": "imperial",
             "dimensions": {"area": area, "box_coverage": {"value": 20, "unit": "sq ft"}}}]


class OneStringUnderscore(unittest.TestCase):
    def test_u1_sq_ft_string(self):
        a = run(floor("500 sq_ft"))
        self.assertEqual(a["status"], "ok", a)
        self.assertEqual(lines(a), lines(run(floor("500 sq ft"))))
        self.assertEqual(lines(a), lines(run(floor({"value": 500, "unit": "sq ft"}))))

    def test_u2_multiword(self):
        self.assertEqual(_split_number_unit("3 cubic_yards", "volume_ft3"),
                         ("3", "cubic_yards"))
        self.assertEqual(_split_number_unit("500 square_feet", "area_ft2"),
                         ("500", "square_feet"))

    def test_u3_unknown_underscore_unit_fails(self):
        self.assertIsNone(_split_number_unit("20 foo_bar", "length_ft"))
        self.assertNotEqual(run(floor("500 foo_bar"))["status"], "ok")

    def test_u4_wrong_group_fails(self):
        self.assertIsNone(_split_number_unit("500 cubic_yards", "area_ft2"))
        self.assertNotEqual(run(floor("500 cubic_yards"))["status"], "ok")


if __name__ == "__main__":
    unittest.main()
