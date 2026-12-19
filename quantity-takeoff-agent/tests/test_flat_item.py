"""FI1-FI4: one item sent flat at the top level is read as a list of one.

FI1 an explicit 'items' argument is used exactly as before (flat names ignored).
FI2 without 'items', the caller's own assembly/unit_system/dimensions/id become
    one item; nothing is defaulted and the result's audit hash equals the
    same item sent inside 'items'.
FI3 with neither, the engine's missing-items error is unchanged.
FI4 a flat item missing a field gets the engine's own answer for that field
    (no value is invented).
"""
import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

try:
    from adapters import mcp_server as adapter
    from fleet_utils.mcp_compat import field
    HAVE_MCP = hasattr(adapter.mcp, "list_tools")
except Exception:  # pragma: no cover
    HAVE_MCP = False

ITEM = {"id": "slab-1", "assembly": "concrete_slab", "unit_system": "imperial",
        "dimensions": {"length": {"value": "20", "unit": "ft"},
                       "width": {"value": "30", "unit": "ft"},
                       "thickness": {"value": "4", "unit": "in"}}}


def call(arguments):
    out = asyncio.run(adapter.mcp.call_tool("calculate_takeoff", arguments))
    text = out.content[0].text if hasattr(out, "content") else out[0][0].text
    return json.loads(text)


class FlatItemHelper(unittest.TestCase):
    def test_fi1_items_win(self):
        self.assertEqual(adapter._flat_item([ITEM], {"assembly": "wall"}), [ITEM])

    def test_fi2_only_sent_values(self):
        self.assertEqual(adapter._flat_item(None, {"id": None, "assembly": "concrete_slab",
                                                   "unit_system": None, "dimensions": None}),
                         [{"assembly": "concrete_slab"}])

    def test_fi3_nothing_sent(self):
        self.assertIsNone(adapter._flat_item(None, {"id": "x", "assembly": None,
                                                    "unit_system": "SI", "dimensions": None}))


@unittest.skipUnless(HAVE_MCP, "needs the MCP SDK")
class FlatItemCalls(unittest.TestCase):
    def test_fi2_flat_call_equals_items_call(self):
        via_items = call({"items": [ITEM]})
        flat = call(dict(ITEM))
        self.assertEqual(flat["status"], "ok", flat)
        self.assertEqual(flat["data"]["audit_sha256"], via_items["data"]["audit_sha256"])

    def test_fi1_items_plus_stray_flat_is_unchanged(self):
        base = call({"items": [ITEM]})
        mixed = call({"items": [ITEM], "assembly": "something_else"})
        self.assertEqual(mixed["data"]["audit_sha256"], base["data"]["audit_sha256"])

    def test_fi3_no_items_no_flat_still_names_items(self):
        out = call({"options": {}})
        self.assertEqual((out["field"], out["value"]), ("items", None))
        self.assertIn("missing required argument 'items'", out["message"])

    def test_fi4_flat_without_unit_system_is_not_defaulted(self):
        sent = {k: v for k, v in ITEM.items() if k != "unit_system"}
        # QT12: units that disagree give no system, so none is defaulted.
        sent["dimensions"] = {**ITEM["dimensions"],
                              "thickness": {"value": "100", "unit": "mm"}}
        out = call(sent)
        self.assertEqual((out["status"], out["field"]), ("error", "unit_system"))

    def test_fi4_qt12_flat_system_read_from_agreeing_units(self):
        sent = {k: v for k, v in ITEM.items() if k != "unit_system"}
        out = call(sent)
        self.assertEqual(out["status"], "ok", out)
        geometry = out["data"]["line_items"][0]["geometry"]
        self.assertEqual((geometry["unit_system"], geometry["unit_system_basis"]),
                         ("imperial", "dimension_units"))

    def test_schema_documents_flat_names_and_keeps_items_optional(self):
        tools = asyncio.run(adapter.mcp.list_tools())
        schema = field(next(t for t in tools if t.name == "calculate_takeoff"), "inputSchema")
        for name in ("assembly", "unit_system", "dimensions", "id"):
            self.assertTrue(schema["properties"][name].get("description"), name)
            self.assertNotIn(name, schema.get("required", []))


if __name__ == "__main__":
    unittest.main()
