"""RQ3: scan_regulations and monitor_changes compute nothing without a
jurisdiction, so their schemas say "Required:" (without listing it in
"required", FH3); a call without it still reaches the engine and gets
first_call_help, and a correct call is unchanged."""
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

TOOLS = ("scan_regulations", "monitor_changes")


def call(name, arguments):
    out = asyncio.run(adapter.mcp.call_tool(name, arguments))
    text = out.content[0].text if hasattr(out, "content") else out[0][0].text
    return json.loads(text)


@unittest.skipUnless(HAVE_MCP, "needs the MCP SDK")
class RequiredJurisdiction(unittest.TestCase):
    def schema(self, name):
        tools = asyncio.run(adapter.mcp.list_tools())
        return field(next(t for t in tools if t.name == name), "inputSchema")

    def test_rq3_description_says_required_and_names_values_fh3_holds(self):
        for name in TOOLS:
            with self.subTest(tool=name):
                schema = self.schema(name)
                text = schema["properties"]["jurisdiction"].get("description") or ""
                self.assertTrue(text.startswith("Required: "), text)
                for value in ("eu", "uk", "us", "california", "ca", "global"):
                    self.assertIn(value, text)
                self.assertIn("ca is Canada", text)
                self.assertNotIn("jurisdiction", schema.get("required", []))  # FH3

    def test_rq3_omitting_it_still_reaches_the_engine_with_help(self):
        for name in TOOLS:
            with self.subTest(tool=name):
                out = call(name, {})
                self.assertEqual(out["status"], "error")
                self.assertIn("first_call_help", out)

    def test_rq3_a_correct_call_is_unchanged(self):
        for name, args in (("scan_regulations", {"jurisdiction": "california"}),
                           ("monitor_changes", {"jurisdiction": "eu"})):
            with self.subTest(tool=name):
                out = call(name, args)
                self.assertEqual(out["status"], "success")


if __name__ == "__main__":
    unittest.main()
