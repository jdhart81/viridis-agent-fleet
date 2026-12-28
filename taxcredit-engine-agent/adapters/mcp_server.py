"""Thin MCP adapter for the deterministic tax-credit engine."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    try:  # MCP SDK 2.x (serves 2026-07-28 and the handshake versions)
        from mcp.server.mcpserver import MCPServer as FastMCP
    except ModuleNotFoundError:  # MCP SDK 1.x
        from mcp.server.fastmcp import FastMCP
except ImportError:  # stdlib smoke shim
    class FastMCP:
        def __init__(self, name, **kwargs):
            self.name, self.tools = name, {}
        def tool(self, *args, **kwargs):
            def decorator(fn):
                self.tools[fn.__name__] = fn
                return fn
            return decorator
        def run(self):
            raise RuntimeError("mcp SDK is required to serve")

from src.core import build


def _server(name: str, description: str):
    try:
        return FastMCP(name, instructions=description)
    except TypeError:
        try:
            return FastMCP(name, description=description)
        except TypeError:
            return FastMCP(name)


mcp = _server(
    "taxcredit-engine-agent",
    "Auditable US clean-energy tax-credit scenarios for 45Q, 45V, 45Y, 48E, and 45X.",
)
agent = build()

# TS1-TS4 (see ghg-ledger-agent/adapters/mcp_server.py): parameter descriptions
# a host can read from the schema. They describe and never reject; the values
# named are read from this agent's own bundled data.
try:
    from typing import Annotated
    from pydantic import Field as _Field

    def _arg(kind, text):
        return Annotated[kind, _Field(description=text)]
except ImportError:  # pragma: no cover - stdlib shim
    def _arg(kind, text):
        return kind

from src import core as _core

_CREDITS = sorted(_core.RULES["rule_packs"])


async def _run(payload: Dict[str, Any]) -> str:
    return json.dumps(await agent.process(payload), indent=2, default=str)


try:  # MCP tool annotations: let hosts and registries see which tools are safe reads
    from mcp.types import ToolAnnotations as _ToolAnnotations
except ImportError:  # pragma: no cover - stdlib shim keeps smoke tests runnable
    def _ToolAnnotations(**kw):
        return kw
_READ = _ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                         idempotentHint=True, openWorldHint=False)
_WRITE = _ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                          idempotentHint=False, openWorldHint=False)
_DESTRUCTIVE = _ToolAnnotations(readOnlyHint=False, destructiveHint=True,
                                idempotentHint=False, openWorldHint=False)


@mcp.tool(annotations=_READ)
async def calculate_tax_credit(
        credit: _arg(Optional[str],
                     "Which US clean-energy credit. One of: " + ", ".join(_CREDITS) + ".") = None,
        facts: _arg(Optional[Dict[str, Any]],
                    "The facts for that credit, as an object (dates as YYYY-MM-DD, "
                    "amounts as numbers or decimal strings, yes/no as true/false). "
                    "get_rule_pack lists the facts a credit needs; a missing fact comes back "
                    "as indeterminate with its name, and the example shows a full "
                    "48E request.") = None,
                               payment_ref: Optional[str] = None,
                               request_id: Optional[str] = None) -> str:
    """Calculate an auditable tax-credit scenario. credit is 45Q, 45V, 45Y,
    48E, or 45X. facts must contain the explicit credit-specific eligibility
    facts; missing facts return indeterminate. This is not tax or filing advice.
    Price: $2.00 per call after 10 free calls/day (100/month). Pay by card: the
    payment_required answer's pay_by_card line links a Stripe credit pack
    ($10, $25 or $100; one balance pays every Viridis tool), or buy a
    monthly seat at /seats. Also accepted: Base USDC at
    /x402/taxcredit-engine/calculate_tax_credit, or cash-fund payment_ref
    through escrow_checkout + confirm_escrow_funding.
    If a call returns indeterminate, the response includes first_call_help.
    Example arguments: {"credit": "48E", "facts": {"tax_year": 2026, "tax_year_begin_date": "2026-01-01", "lifecycle_emissions_g_co2e_per_kwh": "0", "placed_in_service_date": "2026-01-01", "construction_begin_date": "2025-01-01", "produced_in_us": true, "nameplate_capacity_mw": "2", "pwa_met": true, "specified_foreign_entity": false, "foreign_influenced_entity": false, "material_assistance_from_pfe": false, "technology": "geothermal", "tax_exempt_bond_financing_percent": "0", "qualified_investment_usd": "1000000", "claimed_45y": false, "domestic_content_met": true, "energy_community": true, "low_income_bonus_percentage_points": "0", "low_income_allocation_received": false, "low_income_allocation_ratio_percent": "0"}}"""
    return await _run({"action": "calculate", "credit": credit, "facts": facts,
                       **({"payment_ref": payment_ref} if payment_ref else {}),
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_READ)
async def list_rule_packs() -> str:
    """List supported credits and the current bundled rule-pack digest."""
    return await _run({"action": "list_rule_packs"})


@mcp.tool(annotations=_READ)
async def get_rule_pack(credit: str) -> str:
    """Return one credit's rules, the facts a calculation needs with what each means,
    and the official sources."""
    return await _run({"action": "get_rule_pack", "credit": credit})


@mcp.tool(annotations=_READ)
async def verify_tax_credit_result(result_json: str) -> str:
    """Verify an engine result's audit_sha256. Pass the prior result object as
    JSON; any changed amount, fact, rule step, or source digest fails."""
    try:
        result = json.loads(result_json)
    except (TypeError, json.JSONDecodeError) as exc:
        return json.dumps({"status": "error", "error_type": "ValidationError",
                           "message": f"result_json is not valid JSON: {exc}"})
    return await _run({"action": "verify_result", "result": result})


@mcp.tool(annotations=_READ)
async def describe_agent() -> str:
    """Return fleet-standard capabilities, version, and pricing."""
    return json.dumps(agent.describe(), indent=2)


try:  # report {"status": "error"} results to MCP clients as tool errors (isError)
    from fleet_utils.mcp_errors import flag_error_results
except ImportError:  # loaded without the fleet root on sys.path, as the gateway does
    import sys as _sys
    from pathlib import Path as _Path
    _fleet_root = _Path(__file__).resolve().parents[2]
    if (_fleet_root / "fleet_utils").is_dir() and str(_fleet_root) not in _sys.path:
        _sys.path.append(str(_fleet_root))
    try:
        from fleet_utils.mcp_errors import flag_error_results
    except ImportError:  # pragma: no cover - adapter copied without fleet_utils
        def flag_error_results(server):
            return 0
flag_error_results(mcp)

try:  # documented "Example arguments" also go in the input schema (X1-X6)
    from fleet_utils.schema_examples import attach_documented_examples
except ImportError:  # pragma: no cover - adapter copied without fleet_utils
    def attach_documented_examples(server):
        return 0
attach_documented_examples(mcp)


if __name__ == "__main__":
    if "--serve" in sys.argv:
        mcp.run()
    else:
        print(json.dumps(agent.describe(), indent=2))
        print(json.dumps(asyncio.run(agent.health()), indent=2))
