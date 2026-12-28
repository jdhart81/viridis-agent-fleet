"""QT15: tile, flooring, trim and cabinets."""
import asyncio
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.core import PACK, build  # noqa: E402


def ft(value):
    return {"value": str(value), "unit": "ft"}


def inch(value):
    return {"value": str(value), "unit": "in"}


def sf(value):
    return {"value": str(value), "unit": "ft2"}


class FinishesTest(unittest.TestCase):
    def setUp(self):
        self.core = build()

    def call(self, assembly, system="imperial", **dimensions):
        return asyncio.run(self.core.process({"action": "calculate_takeoff", "items": [
            {"id": "x", "assembly": assembly, "unit_system": system, "dimensions": dimensions}]}))

    def lines(self, assembly, system="imperial", **dimensions):
        response = self.call(assembly, system, **dimensions)
        self.assertEqual(response["status"], "ok", response)
        self.assertTrue(self.core.verify_result(response["data"])["valid"])
        return {line["unit"]: line for line in response["data"]["line_items"]}

    def test_tile(self):
        # 120 ft2 of 12 x 24 in tile = 60; 10 percent waste = 66.
        for area in ({"area": sf(120)}, {"length": ft(12), "width": ft(10)}):
            line = self.lines("tile", tile_length=inch(24), tile_width=inch(12), **area)["tile"]
            self.assertEqual((line["net_qty"], line["purchase_qty"]), ("60.000", "66"))
            self.assertEqual(line["operands"]["joints"], "ignored")

    def test_tile_size_is_never_assumed(self):
        data = self.call("tile", area=sf(120))["data"]
        self.assertEqual(data["takeoff_status"], "indeterminate")
        self.assertEqual(data["indeterminate"][0]["field"], "tile_length")

    def test_flooring(self):
        lines = self.lines("flooring", length=ft(15), width=ft(12))
        self.assertEqual(set(lines), {"ft2"})
        self.assertEqual((lines["ft2"]["net_qty"], lines["ft2"]["purchase_qty"]), ("180.000", "198"))
        lines = self.lines("flooring", area=sf(180), box_coverage=sf(20))
        self.assertEqual((lines["box"]["net_qty"], lines["box"]["purchase_qty"]), ("9.000", "10"))

    def test_trim_room_less_door(self):
        # 2 x (15 + 12) - 3 = 51 lf; 56.1 with waste; 8 ft stock.
        lines = self.lines("trim", room_length=ft(15), room_width=ft(12),
                           opening_width=ft(3), stock_length=ft(8))
        self.assertEqual((lines["lf"]["net_qty"], lines["lf"]["purchase_qty"]), ("51.000", "57"))
        self.assertEqual((lines["piece"]["net_qty"], lines["piece"]["purchase_qty"]), ("6.375", "8"))
        self.assertEqual(self.lines("trim", length=ft(51))["lf"]["purchase_qty"], "57")

    def test_trim_refuses_two_lengths_and_oversized_openings(self):
        self.assertEqual(self.call("trim", length=ft(10), room_length=ft(9),
                                   room_width=ft(9))["status"], "error")
        for assembly in ("trim", "cabinets"):
            response = self.call(assembly, length=ft(10), opening_width=ft(10))
            self.assertEqual((response["status"], response["field"]), ("error", "opening_width"))
        self.assertEqual(self.call("trim", room_length=ft(9))["data"]["takeoff_status"],
                         "indeterminate")

    def test_cabinets_are_linear_feet_not_a_count(self):
        line = self.lines("cabinets", length=ft(12), opening_width=inch(30))
        self.assertEqual(set(line), {"lf"})
        self.assertEqual((line["lf"]["net_qty"], line["lf"]["purchase_qty"]), ("9.500", "9.50"))
        self.assertIn("not a count", line["lf"]["purchase_rounding"]["note"])

    def test_metric_matches_imperial(self):
        m = {"value": "3.048", "unit": "m"}
        metric = self.lines("cabinets", "SI", length=m)["lf"]
        self.assertAlmostEqual(Decimal(metric["net_qty"]), Decimal("10"), places=2)

    def test_every_assembly_is_described(self):
        for name in ("tile", "flooring", "trim", "cabinets"):
            described = self.core.get_assembly(name)
            self.assertTrue(described["sources"] and described["formula"])
            self.assertIn(PACK["assemblies"][name]["trade"], ("finishes", "cabinetry"))


if __name__ == "__main__":
    unittest.main()
