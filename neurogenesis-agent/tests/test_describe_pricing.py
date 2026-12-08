"""VL2: describe_agent tells an outside caller the price and how to pay.

VL2a describe() carries a pricing section with the per-call price and the
     free tier (daily and monthly), matching the gateway's live terms
VL2b pay options are card first (pack, then auto-refill), then x402, escrow;
     no seat is offered, because no seat plan covers neurogenesis
VL2c paid_tools are exactly the gated actions (KNOWN - READ) and free_tools
     exactly the read actions; every one is a real MCP tool
VL2d the MCP describe_agent tool output includes the same section, and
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
    return core.build().describe()["pricing"]


def test_vl2a_price_and_free_tier():
    p = _pricing()
    assert p["price_usd_per_call"] == "0.25"
    assert p["currency"] == "USD"
    assert p["free_calls_per_day"] == 10
    assert p["free_calls_per_month"] == 100


def test_vl2b_card_first_order_no_seat():
    rails = [o.split(":", 1)[0] for o in _pricing()["pay_with"]]
    assert rails == ["card", "card", "x402", "escrow"]
    assert "pack" in _pricing()["pay_with"][0]
    assert "auto-refill" in _pricing()["pay_with"][1]
    assert not any("seat" in o for o in _pricing()["pay_with"])
    assert "Pay by card:" in _pricing()["how_to_pay"]


def test_vl2c_tool_lists_match_the_gate():
    from adapters import mcp_server
    c = core.NeurogenesisCore
    p = _pricing()
    assert set(p["paid_tools"]) == set(c.KNOWN_ACTIONS - c.READ_ACTIONS)
    assert set(p["free_tools"]) == ({a for a in c.READ_ACTIONS if a != "describe"}
                                    | {"describe_agent"})
    for tool in p["paid_tools"] + p["free_tools"]:
        assert hasattr(mcp_server, tool), tool


def test_vl2d_mcp_describe_agent_includes_pricing():
    from adapters import mcp_server
    out = json.loads(asyncio.run(mcp_server.describe_agent()))
    assert out["pricing"]["pay_with"][0].startswith("card:")
    assert out["pricing"]["price_usd_per_call"] == "0.25"
    copy = core.build().describe()
    copy["pricing"]["pay_with"].clear()
    assert core.PRICING["pay_with"]
