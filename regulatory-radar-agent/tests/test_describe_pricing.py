"""VL1: describe_agent tells an outside caller the price and how to pay.

VL1a describe() carries a pricing section with the per-call price and the
     free tier (daily and monthly)
VL1b pay options are card first, then seat, x402, escrow
VL1c every paid tool named in pricing is a real MCP tool; watch_changes is
     seat-only, not sold per call
VL1d the MCP describe_agent tool output includes the same section
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from src import core  # noqa: E402


def test_vl1a_price_and_free_tier():
    p = core.RegulatoryRadarCore().describe()["pricing"]
    assert p["price_usd_per_call"] == "0.25"
    assert p["free_calls_per_day"] == 10
    assert p["free_calls_per_month"] == 20


def test_vl1b_card_first_order():
    rails = [o.split(":", 1)[0] for o in
             core.RegulatoryRadarCore().describe()["pricing"]["pay_with"]]
    first_non_card = rails.index("x402")
    assert rails[0] == "card"
    assert all(r == "card" for r in rails[:first_non_card])
    assert rails[first_non_card:] == ["x402", "escrow"]
    assert any("seat" in o for o in
               core.RegulatoryRadarCore().describe()["pricing"]["pay_with"]
               [:first_non_card])


def test_vl1c_paid_tools_are_real_tools():
    from adapters import mcp_server
    p = core.RegulatoryRadarCore().describe()["pricing"]
    for tool in p["paid_tools"]:
        assert hasattr(mcp_server, tool), tool
    assert "watch_changes" not in p["paid_tools"]
    assert "watch_changes" in p["seat_only_tools"]


def test_vl1d_mcp_describe_agent_includes_pricing():
    from adapters import mcp_server
    out = json.loads(asyncio.run(mcp_server.describe_agent()))
    assert out["pricing"]["pay_with"][0].startswith("card:")
    # describe() returns a copy: callers cannot mutate the shared constant
    out_core = core.RegulatoryRadarCore().describe()
    out_core["pricing"]["pay_with"].clear()
    assert core.PRICING["pay_with"]


def test_x1_x402_tools_have_routes_named():
    """X1: only tools with a hosted x402 route are named for x402; the MCP
    scan_regulations text states the same monthly number as pricing."""
    from adapters import mcp_server
    p = core.RegulatoryRadarCore().describe()["pricing"]
    assert p["x402_per_call_tools"] == ["scan_regulations", "monitor_changes",
                                        "watch_changes"]
    assert "assess_compliance" not in p["x402_per_call_tools"]
    assert "build_evidence_pack" not in p["x402_per_call_tools"]
    doc = mcp_server.scan_regulations.__doc__ or ""
    assert "(%d/month)" % p["free_calls_per_month"] in doc
