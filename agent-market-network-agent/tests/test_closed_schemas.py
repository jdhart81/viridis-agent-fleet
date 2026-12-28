"""NCS1-NCS4: the market network closes its own tool input schemas."""
import asyncio
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MARKET_STATE_DB", ":memory:")

import adapters.mcp_server as market_mcp  # noqa: E402
from adapters import closed_schemas  # noqa: E402
from fleet_utils.mcp_compat import field  # noqa: E402

mcp = market_mcp.mcp
WRITES = ("publish_agent_profile", "publish_security_attestation", "post_work",
          "submit_offer", "submit_delivery", "submit_usefulness_feedback",
          "send_agent_message")


def _tools():
    return {t.name: t for t in asyncio.run(mcp.list_tools())}


def test_ncs1_every_tool_declares_closed_schema():
    tools = _tools()
    assert market_mcp.CLOSED_SCHEMAS_REPORT["skipped"] == {}
    for name, tool in tools.items():
        assert field(tool, "inputSchema").get("additionalProperties") is False, name
    for name in WRITES:
        assert name in tools


def test_ncs2_valid_call_unchanged():
    result = asyncio.run(mcp.call_tool("get_work", {"work_id": "missing-work"}))
    assert result is not None
    props = field(_tools()["get_work"], "inputSchema")["properties"]
    assert "work_id" in props


def test_ncs3_unknown_field_rejected_by_name():
    with pytest.raises(Exception) as err:
        out = asyncio.run(mcp.call_tool("get_work", {"work_id": "x", "smuggled": 1}))
        # some SDKs return an isError result instead of raising
        if getattr(out, "isError", False) or getattr(out, "is_error", False):
            raise RuntimeError(str(out))
    assert "smuggled" in str(err.value)


def test_ncs4_disabled_and_idempotent(monkeypatch):
    again = closed_schemas.apply(mcp)
    assert again["skipped"] == {} and set(again["closed"]) == set(_tools())
    monkeypatch.setenv("MARKET_CLOSED_SCHEMAS", "0")
    assert closed_schemas.apply(mcp)["skipped"] == {"*": "disabled"}
