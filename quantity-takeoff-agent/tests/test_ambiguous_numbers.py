"""QT14: a size with one comma that can be read two ways is asked about, never guessed.

"1,200 m" is 1200 m where a comma groups thousands and 1.2 m where a comma is
the decimal mark. QT13 refused it but offered {"value": "1200", "unit": "m"} as
the example to send back, which is 1,000 times too big for the second reading.

Invariants
  A1 an ambiguous size is still refused: same status, error_type, field, value;
  A2 the message names both readings and carries no ready-to-send example of
     either one, so nothing can be copied back without choosing;
  A3 each reading, sent back explicitly, computes, and the two results differ by
     exactly 1,000 (dot's slab: 240 m3 against 0.24 m3);
  A4 this holds wherever a dimension is read: text, {value}, {value, unit},
     dimension_units, length and area, one flat item, upstream millimetres;
  A5 a number only one reading fits keeps its exact example ("1,200,000",
     "1,200.5" group thousands; "0,500" is 0.500, never 500);
  A6 nothing that was accepted before is refused, and nothing new is accepted.
"""
import asyncio
import json
import re
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from src.core import build  # noqa: E402

EXAMPLE = re.compile(r'\{"value": "[^"]*", "unit": "[^"]*"\}')


def call(items, options=None):
    return asyncio.run(build().process({"action": "calculate_takeoff", "items": items,
                                        "options": options or {}}))


def slab(length, **extra):
    return {"id": "s", "assembly": "concrete_slab", "unit_system": "SI",
            "dimensions": {"length": length, "width": {"value": "2", "unit": "m"},
                           "thickness": {"value": "100", "unit": "mm"}}, **extra}


def paint(area):
    return {"id": "p", "assembly": "paint", "unit_system": "SI",
            "dimensions": {"area": area, "coats": 1}}


def net_ft3(response):
    assert response["status"] == "ok", response
    return Decimal(response["data"]["line_items"][0]["operands"]["net_ft3"])


def examples(message):
    return [json.loads(m) for m in EXAMPLE.findall(message)]


class AmbiguousNumbers(unittest.TestCase):
    def ask(self, response, field, value, big, small):
        self.assertEqual((response["status"], response["error_type"],
                          response["field"], response["value"]),
                         ("error", "ValidationError", field, value))
        self.assertIn(f"{big} or {small}", response["message"])
        self.assertEqual(examples(response["message"]), [], response["message"])

    def test_a1_a2_asks_which_and_offers_no_ready_example(self):
        self.ask(call([slab("1,200 m")]), "length", "1,200 m", "1200 m", "1.2 m")
        for text, big, small in (("1,200 mm", "1200 mm", "1.2 mm"),
                                 ("12,345 ft", "12345 ft", "12.345 ft"),
                                 ("2,000 feet", "2000 feet", "2 feet"),
                                 ("1,200", "1200", "1.2"),
                                 ("1,200'", "1200", "1.2"),
                                 ("1,200 parsecs", "1200", "1.2")):
            with self.subTest(text=text):
                self.ask(call([slab(text)]), "length", text, big, small)

    def test_a3_each_confirmed_value_computes_and_they_differ_by_1000(self):
        big = net_ft3(call([slab({"value": "1200", "unit": "m"})]))
        small = net_ft3(call([slab({"value": "1.2", "unit": "m"})]))
        self.assertEqual(net_ft3(call([slab("1200 m")])), big)
        self.assertEqual(net_ft3(call([slab("1.2 m")])), small)
        m3 = Decimal("0.3048") ** 3
        self.assertAlmostEqual(big * m3, Decimal("240"), places=6)
        self.assertAlmostEqual(small * m3, Decimal("0.24"), places=9)
        self.assertAlmostEqual(big / small, Decimal(1000), places=9)

    def test_a4_every_way_a_dimension_is_sent(self):
        both = ("1200 m", "1.2 m")
        self.ask(call([slab({"value": "1,200 m"})]), "length", {"value": "1,200 m"}, *both)
        self.ask(call([slab({"value": "1,200", "unit": "m"})]), "length", "1,200", *both)
        self.ask(call([slab({"value": "1,200 m", "unit": "m"})]), "length", "1,200 m", *both)
        self.ask(call([slab("1,200", dimension_units={"length": "m"})]), "length",
                 "1,200", *both)
        self.ask(call([paint("1,200 m2")]), "area", "1,200 m2", "1200 m2", "1.2 m2")
        self.ask(call([paint({"value": "1,200", "unit": "sq ft"})]), "area", "1,200",
                 "1200 sq ft", "1.2 sq ft")
        upstream = {"id": "u", "assembly": "concrete_slab",
                    "dimensions_mm": {"length": "1,200", "width": 2000, "thickness": 100}}
        self.ask(call([upstream]), "length", "1,200", "1200 mm", "1.2 mm")

    def test_a5_one_possible_reading_keeps_its_exact_example(self):
        for text, value in (("1,200,000 mm", "1200000"), ("1,200.5 mm", "1200.5"),
                            ("0,500 mm", "0.500")):
            with self.subTest(text=text):
                r = call([slab(text)])
                self.assertEqual((r["status"], r["field"], r["value"]),
                                 ("error", "length", text))
                self.assertEqual(examples(r["message"]), [{"value": value, "unit": "mm"}])
        r = call([slab("0,500")])
        self.assertEqual({e["value"] for e in examples(r["message"])}, {"0.500"})
        self.assertNotIn('"0500"', call([slab("0,500 m")])["message"])
        for text in ("00,500 m", "012,500 m", "0,500,000 m", "0,500.5 m"):   # no valid reading
            with self.subTest(text=text):
                r = call([slab(text)])
                self.assertEqual(r["status"], "error")
                self.assertNotIn("500", "".join(e["value"] for e in examples(r["message"])))

    def test_a5_conflicting_units_are_not_asked_as_one_unit(self):
        r = call([slab({"value": "1,200 m", "unit": "ft"})])
        self.assertEqual((r["status"], r["field"]), ("error", "length"))
        self.assertNotIn(" or ", r["message"])

    def test_a6_accepted_inputs_are_unchanged(self):
        base = net_ft3(call([slab({"value": "1200", "unit": "m"})]))
        for ok in ("1200 m", {"value": 1200, "unit": "m"}, {"value": "1200.0", "unit": "m"},
                   "1.2e3 m", {"value": "1200 m"}):
            with self.subTest(ok=ok):
                self.assertEqual(net_ft3(call([slab(ok)])), base)
        for bad in ("1,20 m", "1 200 m", "-1,200 m", "1.200,5 m"):
            self.assertEqual(call([slab(bad)])["status"], "error", bad)


if __name__ == "__main__":
    unittest.main()
