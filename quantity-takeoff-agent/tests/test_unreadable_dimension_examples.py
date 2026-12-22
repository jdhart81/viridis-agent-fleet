"""QT13: an unreadable dimension text is refused as before, with a corrected example.

Scorecard 2026-12-21: quantity-takeoff refused 7 outside calls today on a
dimension sent as text it cannot read (`invalid:length:text` 4,
`invalid:area:text` 3). The refusal said "has no explicit unit" even for
"1,200 sq ft" or 20'6", which do carry a unit, and gave no example to retry with.

Invariants
  E1 every text refused before is still refused: status error, error_type
     ValidationError, the same field and the same value (nothing new accepted);
  E2 the message names the text and gives a {value, unit} example;
  E3 each example, sent back as the dimension, computes, and gives exactly the
     quantities of the equivalent explicit input (the example is exact);
  E4 a bare number is never given one guessed unit: both an imperial and a
     metric example are offered;
  E5 readable inputs are unchanged (same quantities as before).

A number that fits two readings ("1,200 ft") has no exact example, so it gets a
question instead: QT14, test_ambiguous_numbers.py.
"""
import asyncio
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from src.core import build  # noqa: E402

EXAMPLE = re.compile(r'\{"value": "[^"]*", "unit": "[^"]*"\}')


def call(core, items):
    return asyncio.run(core.process({"action": "calculate_takeoff",
                                     "items": items, "options": {}}))


def slab(length, unit_system="imperial"):
    return {"id": "s", "assembly": "concrete_slab", "unit_system": unit_system,
            "dimensions": {"length": length, "width": {"value": "30", "unit": "ft"},
                           "thickness": {"value": "4", "unit": "in"}}}


def paint(area):
    return {"id": "p", "assembly": "paint", "unit_system": "imperial",
            "dimensions": {"area": area, "coats": 2}}


def qty(response):
    assert response["status"] == "ok", response
    return [(l["material"], l["unit"], l["net_qty"], l.get("order_qty"))
            for l in response["data"]["line_items"]]


def examples(message):
    return [json.loads(m) for m in EXAMPLE.findall(message)]


LENGTH_CASES = {        # text -> the exact equivalent {value, unit}
    "20'": ("20", "ft"),
    '246"': ("246", "in"),
    "20 ft 6 in": ("246", "in"),
    "20'6\"": ("246", "in"),
    "20' 6\"": ("246", "in"),
    "20'-6\"": ("246", "in"),
    "1,200.5 ft": ("1200.5", "ft"),
}
AREA_CASES = {"1,200,000 sq ft": ("1200000", "sq ft"), "1,200.5 ft2": ("1200.5", "ft2")}


class UnreadableDimensionExamples(unittest.TestCase):
    def setUp(self):
        self.core = build()

    def test_e1_still_refused_same_field_and_value(self):
        for bad in ("20", "20'", '20"', "20 ft 6 in", "twenty ft", "20 parsecs", "-",
                    "1,200 ft", 20):
            with self.subTest(bad=bad):
                r = call(self.core, [slab(bad)])
                self.assertEqual(r["status"], "error", r)
                self.assertEqual(r["error_type"], "ValidationError")
                self.assertEqual(r["field"], "length")
                self.assertEqual(r["value"], bad)
        r = call(self.core, [slab({"value": "1,200 ft"})])
        self.assertEqual((r["status"], r["field"], r["value"]),
                         ("error", "length", {"value": "1,200 ft"}))
        for bad in AREA_CASES:
            r = call(self.core, [paint(bad)])
            self.assertEqual((r["status"], r["field"], r["value"]), ("error", "area", bad))

    def test_e2_message_names_text_and_gives_example(self):
        for bad in list(LENGTH_CASES) + ["twenty ft", "20 parsecs", "-", "20"]:
            with self.subTest(bad=bad):
                r = call(self.core, [slab(bad)])
                self.assertIn(repr(bad), r["message"])
                self.assertTrue(examples(r["message"]), r["message"])

    def test_e3_examples_are_exact(self):
        for bad, (value, unit) in LENGTH_CASES.items():
            with self.subTest(bad=bad):
                r = call(self.core, [slab(bad)])
                found = examples(r["message"])
                self.assertEqual(found[0], {"value": value, "unit": unit})
                self.assertEqual(qty(call(self.core, [slab(found[0])])),
                                 qty(call(self.core, [slab({"value": value, "unit": unit})])))
        self.assertEqual(qty(call(self.core, [slab({"value": "246", "unit": "in"})])),
                         qty(call(self.core, [slab({"value": "20.5", "unit": "ft"})])))
        for bad, (value, unit) in AREA_CASES.items():
            with self.subTest(bad=bad):
                found = examples(call(self.core, [paint(bad)])["message"])
                self.assertEqual(found, [{"value": value, "unit": unit}])
                self.assertEqual(qty(call(self.core, [paint(found[0])])),
                                 qty(call(self.core, [paint({"value": value,
                                                             "unit": "ft2"})])))
        for bad in ("twenty ft", "20 parsecs", "-"):     # generic examples compute
            for example in examples(call(self.core, [slab(bad)])["message"]):
                system = "imperial" if example["unit"] == "ft" else "SI"
                item = slab(example, system)
                if system == "SI":
                    item["dimensions"].update(width={"value": "9", "unit": "m"},
                                              thickness={"value": "100", "unit": "mm"})
                self.assertEqual(call(self.core, [item])["status"], "ok", example)

    def test_e4_bare_number_gets_both_systems(self):
        for bad in ("20", 20, {"value": "20"}):
            with self.subTest(bad=bad):
                found = examples(call(self.core, [slab(bad)])["message"])
                self.assertEqual(found, [{"value": "20", "unit": "ft"},
                                         {"value": "20", "unit": "m"}])
        found = examples(call(self.core, [paint("1,200,000")])["message"])
        self.assertEqual(found, [{"value": "1200000", "unit": "ft2"},
                                 {"value": "1200000", "unit": "m2"}])

    def test_e5_readable_inputs_unchanged(self):
        base = qty(call(self.core, [slab({"value": "20", "unit": "ft"})]))
        for ok in ("20 ft", "20ft", "20 feet", {"value": "20 ft"}):
            self.assertEqual(qty(call(self.core, [slab(ok)])), base)


if __name__ == "__main__":
    unittest.main()
