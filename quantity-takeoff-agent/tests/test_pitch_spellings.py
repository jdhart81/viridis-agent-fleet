"""QT11: common roof-pitch spellings are read losslessly; nothing is guessed.

Invariants
  I1 "6/12", "6 / 12", "6 in 12", "6-in-12", "6 on 12", "6:12 pitch" and
     "6.0:12" give exactly the same quantities as the pack key "6:12";
  I2 the line records the pack key as `pitch` and the caller's text as
     `pitch_as_sent` (only when they differ);
  I3 bare numbers, degrees, percents and runs other than 12 are still
     indeterminate, never guessed;
  I4 a rise the pack has no factor for (11/12) is still indeterminate, and
     the reason names every accepted pitch;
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


def roof(pitch):
    return {"id": "r", "assembly": "asphalt_shingle", "unit_system": "imperial",
            "dimensions": {"area": {"value": "2400", "unit": "ft2"}, "pitch": pitch}}


def call(core, pitch):
    response = asyncio.run(core.process({"action": "calculate_takeoff",
                                         "items": [roof(pitch)], "options": {}}))
    assert response["status"] == "ok", response
    return response["data"]


def qty(data):
    return [(l["material"], l["unit"], l["net_qty"], l["exact_qty"], l["purchase_qty"])
            for l in data["line_items"]]


class PitchSpellings(unittest.TestCase):
    def setUp(self):
        self.core = build()

    def test_I1_I2_spellings_match_pack_key(self):
        base = call(self.core, "6:12")
        self.assertEqual(qty(base)[0][2], "26.832")
        self.assertNotIn("pitch_as_sent", base["line_items"][0]["operands"])
        for sent in ("6/12", "6 / 12", "6 in 12", "6-in-12", "6 IN 12",
                     "6 on 12", "6:12 pitch", "6.0:12", " 6/12 ",
                     {"value": "6/12"}):
            data = call(self.core, sent)
            self.assertEqual(qty(data), qty(base), sent)
            ops = data["line_items"][0]["operands"]
            self.assertEqual(ops["pitch"], "6:12")
            text = sent["value"] if isinstance(sent, dict) else sent
            if text != "6:12":
                self.assertEqual(ops["pitch_as_sent"], text)
        self.assertEqual(qty(call(self.core, "12/12"))[0][2:],
                         qty(call(self.core, "12:12"))[0][2:])

    def test_I3_nothing_guessed(self):
        for sent in ("6", "26.57 deg", "26.57", "50%", "1/2", "6:10", "6/10",
                     "6:12:1", "six/12", "-6/12"):
            data = call(self.core, sent)
            self.assertEqual(data["line_items"], [], sent)
            self.assertEqual(data["indeterminate"][0]["field"], "pitch")
            self.assertEqual(data["indeterminate"][0]["value"], sent)

    def test_I4_out_of_pack_rise_names_accepted(self):
        data = call(self.core, "11/12")
        self.assertEqual(data["line_items"], [])
        reason = data["indeterminate"][0]["reason"]
        for key in PACK["roof_pitch_multipliers"]:
            self.assertIn(key, reason)
        self.assertIn('"6/12"', reason)

    def test_I5_pack_unchanged(self):
        path = Path(core_module.__file__).resolve().parents[1] / "data"
        packs = sorted(path.glob("material_pack*.json"))
        self.assertTrue(packs)
        digest = hashlib.sha256(packs[-1].read_bytes()).hexdigest()
        self.assertEqual(digest, MATERIAL_PACK_SHA256)


if __name__ == "__main__":
    unittest.main()
