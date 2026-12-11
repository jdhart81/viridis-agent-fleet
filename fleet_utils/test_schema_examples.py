"""Tests for fleet_utils.schema_examples (X1 to X6) and the documented examples.

Each adapter that documents "Example arguments" is loaded in its own
subprocess (they share the module names ``adapters`` and ``src``) and read
through a real in-memory MCP client, so what is checked is what a host or a
listing site receives on tools/list and tools/call.

Spec checks added with it (fleet spec check, 2026-12-11):
  D1. Every documented example validates against the tool's input schema.
  D2. Every documented example of a tool that does not reach outside the
      engine (openWorldHint false) runs in-process without an error result.
  D3. The entry argument a listing site must fill (activities, items,
      jurisdiction, framework, credit) carries a schema example.
  D4. A tool the agent declares seat-only says in its own description that
      it is not part of the free calls, and names a free alternative.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")
jsonschema = pytest.importorskip("jsonschema")

from fleet_utils import schema_examples  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
AGENTS = {
    "ghg-ledger-agent": {"calculate_inventory": "activities"},
    "quantity-takeoff-agent": {"calculate_takeoff": "items"},
    "regulatory-radar-agent": {"scan_regulations": "jurisdiction",
                               "monitor_changes": "jurisdiction",
                               "assess_compliance": "entity_profile"},
    "disclosure-compiler-agent": {"compile_disclosure": "framework"},
    "taxcredit-engine-agent": {"calculate_tax_credit": "credit"},
}

PROBE = r"""
import asyncio, json, sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
if sys.argv[3] == "off":
    import fleet_utils.schema_examples as sx
    sx.attach_documented_examples = lambda server: 0
from adapters import mcp_server as adapter
from fleet_utils.mcp_compat import connect, field
from fleet_utils.schema_examples import documented_examples

async def main():
    out = {"tools": {}, "calls": {}}
    async with connect(adapter.mcp) as client:
        tools = await client.list_tools()
        for t in field(tools, "tools"):
            ann = field(t, "annotations")
            out["tools"][field(t, "name")] = {
                "description": field(t, "description") or "",
                "schema": field(t, "inputSchema"),
                "annotations": ann.model_dump() if ann else None}
        if sys.argv[3] == "on":
            for name, info in out["tools"].items():
                if (info["annotations"] or {}).get("openWorldHint"):
                    continue
                for ex in documented_examples(info["description"]):
                    res = await client.call_tool(name, ex)
                    texts = [field(c, "text") for c in field(res, "content") or []]
                    out["calls"].setdefault(name, []).append(
                        {"isError": bool(field(res, "isError")), "text": " ".join(t or "" for t in texts)[:400]})
    out["second_attach"] = __import__("fleet_utils.schema_examples", fromlist=["x"]).attach_documented_examples(adapter.mcp)
    if hasattr(adapter, "agent") and hasattr(adapter.agent, "describe"):
        d = adapter.agent.describe()
        out["seat_only"] = sorted(((d.get("pricing") or {}).get("seat_only_tools") or {}))
    print(json.dumps(out, default=str))

asyncio.run(main())
"""


def probe(agent, mode):
    agent_dir = ROOT / agent
    res = subprocess.run([sys.executable, "-c", PROBE, str(agent_dir), str(ROOT), mode],
                         capture_output=True, text=True, cwd=str(agent_dir), timeout=180)
    assert res.returncode == 0, res.stderr[-3000:]
    return json.loads(res.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module", params=sorted(AGENTS))
def seen(request):
    return request.param, probe(request.param, "on"), probe(request.param, "off")


def _strip_examples(schema):
    if isinstance(schema, dict):
        return {k: _strip_examples(v) for k, v in schema.items() if k != "examples"
                or not isinstance(v, list)}
    if isinstance(schema, list):
        return [_strip_examples(v) for v in schema]
    return schema


def test_only_examples_are_added(seen):                                    # X1
    _, on, off = seen
    assert sorted(on["tools"]) == sorted(off["tools"])
    for name, info in on["tools"].items():
        before = off["tools"][name]
        assert info["description"] == before["description"]
        assert info["annotations"] == before["annotations"]
        assert info["schema"].get("required") == before["schema"].get("required")
        assert set(info["schema"].get("properties", {})) == set(before["schema"].get("properties", {}))
        for prop, spec in info["schema"].get("properties", {}).items():
            old = before["schema"]["properties"][prop]
            assert {k: v for k, v in spec.items() if k != "examples"} == \
                   {k: v for k, v in old.items() if k != "examples"}, (name, prop)
            if "examples" in old:
                assert spec["examples"] == old["examples"]                 # X3


def test_examples_come_from_the_description(seen):                          # X2
    _, on, _ = seen
    for name, info in on["tools"].items():
        docs = schema_examples.documented_examples(info["description"])
        schema = info["schema"]
        if not docs:
            assert "examples" not in schema, name                           # X4
            continue
        assert schema["examples"] == docs
        for prop, spec in schema.get("properties", {}).items():
            if prop in docs[0] and "examples" in spec:
                assert spec["examples"] == [docs[0][prop]], (name, prop)


def test_documented_examples_validate(seen):                                # D1
    _, on, _ = seen
    for name, info in on["tools"].items():
        for ex in schema_examples.documented_examples(info["description"]):
            jsonschema.validate(ex, info["schema"])


def test_documented_examples_run_cleanly(seen):                             # D2
    _, on, _ = seen
    for name, calls in on["calls"].items():
        for call in calls:
            assert not call["isError"], (name, call["text"])
            assert '"status": "error"' not in call["text"], (name, call["text"])


def test_entry_arguments_carry_an_example(seen):                            # D3
    agent, on, _ = seen
    for tool, prop in AGENTS[agent].items():
        spec = on["tools"][tool]["schema"]["properties"][prop]
        assert spec.get("examples"), (tool, prop)
        assert not schema_examples._is_empty(spec["examples"][0])


def test_seat_only_tools_say_so(seen):                                      # D4
    _, on, _ = seen
    for tool in on.get("seat_only", []):
        text = on["tools"][tool]["description"]
        assert "not part of the free calls" in text, tool
        assert "monitor_changes" in text or "scan_regulations" in text, tool


def test_idempotent(seen):                                                  # X5
    _, on, _ = seen
    assert on["second_attach"] == 0


def test_parser_and_shim():                                                 # X4, X6
    assert schema_examples.documented_examples(
        'Do it.\n    Example arguments: {"a": [1, {"b": "}"}], "c": {}} trailing') == \
        [{"a": [1, {"b": "}"}], "c": {}}]
    assert schema_examples.documented_examples("Example arguments: {not json}") == []
    assert schema_examples.documented_examples("no example here") == []
    assert schema_examples.attach_documented_examples(object()) == 0

    class Shim:
        def tool(self, *a, **k):
            return lambda fn: fn
    assert schema_examples.attach_documented_examples(Shim()) == 0
