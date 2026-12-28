"""VSP-003 open input schemas on read-only tools (1.5.0).

Python FastMCP (pydantic) and TypeScript servers on zod v4 publish object
schemas without additionalProperties: false by default, and both SDKs drop
unknown fields when they parse arguments. Before 1.5.0 that alone held
almost every real server at review.

Invariants:
  S1 Open schema on a read-only tool (VSP-002 test, and the name does not
     start with an action word) -> pass, severity low, summary names the tool
     and says it is read-only.
  S2 Open schema on any other tool -> warning/medium with the 1.4.0 wording,
     including send_email that declares itself read-only.
  S3 No schema, or a non-object schema -> finding/high, read-only or not.
  S4 Closed schema -> pass/info, unchanged.
  S5 A read-only server with no annotations, open schemas, no sign-in and an
     inferred policy -> verdict pass (was review in 1.4.0).
  S6 The same server plus one write tool -> verdict review, and only that
     tool carries a VSP-003 warning.
  S7 Read-only for VSP-003 agrees with VSP-002 apart from the action-word
     guard.
  S8 No banned claim words in the new summary.
"""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

CORE_PATH = Path(__file__).resolve().parents[1] / "src" / "core.py"
SPEC = importlib.util.spec_from_file_location(
    "security_preflight_test_vsp003_ro", CORE_PATH)
CORE_MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CORE_MODULE
assert SPEC.loader is not None
SPEC.loader.exec_module(CORE_MODULE)
SecurityPreflightCore = CORE_MODULE.SecurityPreflightCore

OPEN = {"type": "object", "properties": {"q": {"type": "string"}}}
CLOSED = dict(OPEN, additionalProperties=False)
BANNED = re.compile(
    r"\b(secure|safe|guaranteed|audited|certified|verified)\b", re.I)
_DEFAULT = object()


def run(body):
    return asyncio.run(SecurityPreflightCore().process(body))


def payload(tools, auth="none"):
    manifest_tools = []
    for name, hints, schema in tools:
        tool = {"name": name}
        if schema is not _DEFAULT:
            tool["input_schema"] = schema
        if hints is not None:
            tool["annotations"] = hints
        manifest_tools.append(tool)
    names = [t[0] for t in tools]
    return {
        "action": "scan",
        "agent_id": "vsp003-read-only-agent",
        "manifest": {"endpoint": "https://example.test/mcp", "auth": auth,
                     "tools": manifest_tools},
        "policy": {"allowed_tools": names, "denied_tools": [],
                   "approval_required_tools": []},
        "policy_source": "inferred",
    }


def vsp003(result):
    return [c for c in result["evidence"]["checks"]
            if c["check_id"] == "VSP-003"]


@pytest.mark.parametrize("name,hints", [
    ("search_docs", None),
    ("get_page", {}),
    ("list_topics", "not-a-dict"),
    ("get_email", {"readOnlyHint": True}),
    ("lookup", {"readOnlyHint": True, "openWorldHint": True}),
])
def test_s1_read_only_open_schema_passes_low(name, hints):
    [check] = vsp003(run(payload([(name, hints, OPEN)])))
    assert check["status"] == "pass"
    assert check["severity"] == "low"
    assert check["summary"] == (
        f"Tool '{name}' accepts undeclared input fields; it is read-only, "
        "so this does not hold the verdict.")
    assert not BANNED.search(check["summary"])


@pytest.mark.parametrize("name,hints", [
    ("create_ticket", None),
    ("search_docs", {"readOnlyHint": False}),
    ("search_docs", {"readOnlyHint": True, "destructiveHint": True}),
    ("send_email", {"readOnlyHint": True}),
    ("sendEmail", {"readOnlyHint": True}),
    ("delete_user", None),
    ("search_docs", {"readOnlyHint": "true"}),
])
def test_s2_other_open_schema_keeps_warning(name, hints):
    [check] = vsp003(run(payload([(name, hints, OPEN)])))
    assert check["status"] == "warning"
    assert check["severity"] == "medium"
    assert check["summary"] == (
        f"Tool '{name}' accepts undeclared input fields.")


@pytest.mark.parametrize("schema", [_DEFAULT, None, "x", {"type": "array"}])
def test_s3_missing_or_non_object_schema_is_still_a_finding(schema):
    [check] = vsp003(run(payload(
        [("search_docs", {"readOnlyHint": True}, schema)])))
    assert check["status"] == "finding"
    assert check["severity"] == "high"


def test_s4_closed_schema_unchanged():
    [check] = vsp003(run(payload([("create_ticket", None, CLOSED)])))
    assert check["status"] == "pass"
    assert check["severity"] == "info"
    assert check["summary"] == (
        "Tool 'create_ticket' has a closed object input schema.")


READ_ONLY_SERVER = [
    ("search_docs", None, OPEN),
    ("get_page", None, OPEN),
    ("list_topics", None, OPEN),
]


def test_s5_read_only_fastmcp_style_server_passes():
    result = run(payload(READ_ONLY_SERVER))
    assert result["evidence"]["verdict"] == "pass"
    assert result["evidence"]["result_counts"]["warnings"] == 0


def test_s6_one_write_tool_holds_review():
    result = run(payload(READ_ONLY_SERVER + [("create_ticket", None, OPEN)]))
    assert result["evidence"]["verdict"] == "review"
    warned = [c["summary"] for c in vsp003(result)
              if c["status"] == "warning"]
    assert warned == ["Tool 'create_ticket' accepts undeclared input fields."]


@pytest.mark.parametrize("name,hints", [
    ("search_docs", None), ("create_ticket", None),
    ("get_email", {"readOnlyHint": True}), ("lookup", {"readOnlyHint": 1}),
    ("archive", {"destructiveHint": True}), ("fetch_report", "bad"),
])
def test_s7_agrees_with_vsp002(name, hints):
    assert (CORE_MODULE._read_only_for_open_schema(name, hints)
            == CORE_MODULE._read_only(name, hints))
