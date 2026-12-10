"""VL3: describe_agent tells an outside caller the price and how to pay.

VL3a describe() carries a pricing section with the per-call price and the
     free tier (daily and monthly), matching the gateway's live terms
VL3b pay options are card first (pack, then auto-refill), then x402, escrow;
     no seat is offered, because no seat plan covers narrative-engine
VL3c paid_tools are exactly the gated MCP tools (the non-read actions) and
     free_tools exactly the read MCP tools; every one is a real MCP tool
VL3d the MCP describe_agent tool output includes the same section, and
     describe() returns a copy, never the shared constant
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from src import core  # noqa: E402


def _pricing():
    return core.NarrativeEngineCore().describe()["pricing"]


def test_vl3a_price_and_free_tier():
    p = _pricing()
    assert p["price_usd_per_call"] == "0.50"
    assert p["currency"] == "USD"
    assert p["free_calls_per_day"] == 10
    assert p["free_calls_per_month"] == 100


def test_vl3b_card_first_order_no_seat():
    p = _pricing()
    rails = [o.split(":", 1)[0] for o in p["pay_with"]]
    assert rails == ["card", "card", "x402", "escrow"]
    assert "pack" in p["pay_with"][0]
    assert "20 narrative-engine calls" in p["pay_with"][0]   # $10 / $0.50
    assert "auto-refill" in p["pay_with"][1]
    assert not any("seat" in o for o in p["pay_with"])
    assert "Pay by card:" in p["how_to_pay"]


def test_vl3c_tool_lists_match_the_gate():
    from adapters import mcp_server
    c = core.NarrativeEngineCore
    p = _pricing()
    # translate is the only gated action; it is served by translate_narrative
    assert c.KNOWN_ACTIONS - c.READ_ACTIONS == {"translate"}
    assert p["paid_tools"] == ["translate_narrative"]
    assert p["free_tools"] == ["describe_agent"]
    for tool in p["paid_tools"] + p["free_tools"]:
        assert hasattr(mcp_server, tool), tool


def test_vl3d_mcp_describe_agent_includes_pricing():
    from adapters import mcp_server
    out = json.loads(asyncio.run(mcp_server.describe_agent()))
    assert out["pricing"]["pay_with"][0].startswith("card:")
    assert out["pricing"]["price_usd_per_call"] == "0.50"
    copy = core.NarrativeEngineCore().describe()
    copy["pricing"]["pay_with"].clear()
    assert core.PRICING["pay_with"]
