"""RQ1-RQ2: the 'items' schema says it is required (without listing it in
"required", FH3); a call without it is told so and still gets the engine's answer."""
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

from src import core  # noqa: E402

ITEM = {"id": "slab-1", "assembly": "concrete_slab", "unit_system": "imperial",
        "dimensions": {"length": {"value": "20", "unit": "ft"},
                       "width": {"value": "30", "unit": "ft"},
                       "thickness": {"value": "4", "unit": "in"}}}


def call(arguments):
    out = asyncio.run(adapter.mcp.call_tool("calculate_takeoff", arguments))
    text = out.content[0].text if hasattr(out, "content") else out[0][0].text
    return json.loads(text)


class MissingItemsMessage(unittest.TestCase):
    def test_rq2_absent_items_names_the_argument_and_keeps_the_error_shape(self):
        out = asyncio.run(core.build().process({"action": "calculate_takeoff"}))
        self.assertEqual(out["status"], "error")
        self.assertEqual((out["field"], out["value"], out["constraint"]),
                         ("items", None, "array"))                # telemetry key unchanged
        self.assertIn("missing required argument 'items'", out["message"])
        self.assertIn("any other name are not read", out["message"])

    def test_rq2_wrong_type_keeps_its_own_message(self):
        out = asyncio.run(core.build().process(
            {"action": "calculate_takeoff", "items": 5}))
        self.assertEqual(out["message"], "'items' must be an array")


@unittest.skipUnless(HAVE_MCP, "needs the MCP SDK")
class RequiredInDescription(unittest.TestCase):
    def test_rq1_description_says_required_and_fh3_still_holds(self):
        tools = asyncio.run(adapter.mcp.list_tools())
        schema = field(next(t for t in tools if t.name == "calculate_takeoff"), "inputSchema")
        text = schema["properties"]["items"].get("description") or ""
        self.assertTrue(text.startswith("Required: "))
        self.assertIn("any other name are not read", text)
        self.assertNotIn("items", schema.get("required", []))       # FH3

    def test_rq1_omitting_it_still_reaches_the_engine(self):
        out = call({"takeoff_items": [ITEM]})
        self.assertEqual(out["field"], "items")
        self.assertIn("missing required argument", out["message"])

    def test_rq1_a_correct_call_is_unchanged(self):
        direct = asyncio.run(core.build().process(
            {"action": "calculate_takeoff", "items": [ITEM], "options": {}}))
        via = call({"items": [ITEM]})
        self.assertEqual(via["status"], "ok")
        self.assertEqual(via["data"].get("audit_sha256"), direct["data"].get("audit_sha256"))


if __name__ == "__main__":
    unittest.main()
