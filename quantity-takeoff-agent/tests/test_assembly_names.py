"""QT18: assembly names as callers write them.

A1 case, spaces and hyphens read as the pack name; quantities identical.
A2 plural and singular of a pack name read as the pack name.
A3 listed spellings name exactly one assembly (gravel_base, footing, slab_on_grade).
A4 the line records geometry.assembly_read {sent, read_as}; the pack name records none.
A5 an unknown name stays indeterminate, names close pack assemblies, picks none.
A6 deliberately ambiguous names ("shingles", "rebar", "brick") stay indeterminate.
A7 get_assembly reads the same spellings and refuses others with suggestions.
A8 verify_result still passes on a result computed from an alias.
"""
import asyncio
import unittest

from src.core import build, ASSEMBLY_ALIASES, PACK

QTY = ("net_qty", "exact_qty", "purchase_qty", "unit", "material", "assembly")


def run(items):
    return asyncio.run(build().process({"action": "calculate_takeoff",
                                        "items": items, "options": {}}))


def vu(v, u):
    return {"value": v, "unit": u}


SLAB = {"length": vu("20", "ft"), "width": vu("30", "ft"), "thickness": vu("4", "in")}
BOX = {"length": vu("100", "ft"), "width": vu("2", "ft"), "depth": vu("1", "ft")}


def item(assembly, dims):
    return [{"id": "a", "assembly": assembly, "unit_system": "imperial",
             "dimensions": dims}]


def lines(r):
    return [{k: li.get(k) for k in QTY} for li in r["data"]["line_items"]]


class AssemblyNames(unittest.TestCase):
    def same(self, sent, pack, dims):
        a, b = run(item(sent, dims)), run(item(pack, dims))
        self.assertEqual(a["status"], "ok", a)
        self.assertEqual(a["data"]["takeoff_status"], "complete_for_supplied_items", a)
        self.assertEqual(lines(a), lines(b))
        return a

    def test_a1_case_space_hyphen(self):
        for sent in ("Concrete Slab", "concrete-slab", " CONCRETE_SLAB "):
            self.same(sent, "concrete_slab", SLAB)

    def test_a2_plural_singular(self):
        self.same("concrete_slabs", "concrete_slab", SLAB)
        self.same("Concrete Footings", "concrete_footing", BOX)

    def test_a3_listed_spellings(self):
        self.same("gravel_base", "aggregate_base", BOX)
        self.same("gravel base", "aggregate_base", BOX)
        self.same("footings", "concrete_footing", BOX)
        self.same("slab on grade", "concrete_slab", SLAB)
        for name, spellings in ASSEMBLY_ALIASES.items():
            self.assertIn(name, PACK["assemblies"])
            for s in spellings:
                self.assertNotIn(s, PACK["assemblies"])

    def test_a4_records_reading(self):
        a = self.same("gravel_base", "aggregate_base", BOX)
        geo = a["data"]["line_items"][0]["geometry"]
        self.assertEqual(geo["assembly_read"], {"sent": "gravel_base",
                                                "read_as": "aggregate_base"})
        b = run(item("aggregate_base", BOX))
        self.assertNotIn("assembly_read", b["data"]["line_items"][0]["geometry"])

    def test_a5_unknown_names_close_matches(self):
        r = run(item("concret_slab", SLAB) + [{"id": "b", "assembly": "concrete_slab",
                                                "unit_system": "imperial",
                                                "dimensions": SLAB}])
        stuck = r["data"]["indeterminate"]
        self.assertEqual(len(stuck), 1)
        self.assertIn("closest pack assemblies: concrete_slab", stuck[0]["reason"])
        self.assertIn("list_assemblies", stuck[0]["reason"])
        self.assertEqual(stuck[0]["assembly"], "concret_slab")

    def test_a6_ambiguous_names_refused(self):
        for sent in ("shingles", "rebar", "brick", "roofing", "wall_framing", "floor"):
            r = run(item(sent, SLAB))
            data = r.get("data") or {}
            self.assertFalse(data.get("line_items"), (sent, r))

    def test_a7_get_assembly(self):
        agent = build()
        r = asyncio.run(agent.process({"action": "get_assembly",
                                       "assembly_type": "Gravel Base"}))
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(r["data"]["type"], "aggregate_base")
        bad = asyncio.run(agent.process({"action": "get_assembly",
                                         "assembly_type": "concret_wall"}))
        self.assertEqual(bad["status"], "error")
        self.assertIn("concrete_wall", bad["message"])

    def test_a8_verify(self):
        agent = build()
        r = asyncio.run(agent.process({"action": "calculate_takeoff",
                                       "items": item("footing", BOX), "options": {}}))
        v = asyncio.run(agent.process({"action": "verify_result", "result": r["data"]}))
        self.assertEqual(v["status"], "ok", v)
        self.assertTrue(v["data"].get("verified", v["data"].get("valid")), v)


if __name__ == "__main__":
    unittest.main()
