"""Thin MCP adapter for the deterministic Viridis quantity-takeoff engine."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    try:  # MCP SDK 2.x (serves 2026-07-28 and the handshake versions)
        from mcp.server.mcpserver import MCPServer as FastMCP
    except ModuleNotFoundError:  # MCP SDK 1.x
        from mcp.server.fastmcp import FastMCP
except ImportError:  # stdlib contract-test shim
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
    "quantity-takeoff-agent",
    "Deterministic auditable construction material quantities with bundled factors, locked waste, conservative purchase rounding, and notary-ready audit hashes.",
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

try:
    from pydantic import BaseModel, ConfigDict
    from src import core as _core

    _ASSEMBLIES = sorted(_core.PACK["assemblies"])
    _UNIT_SYSTEMS = sorted(_core.PACK["unit_systems"])

    class TakeoffItem(BaseModel):
        """One thing to quantify: an assembly and its dimensions."""
        model_config = ConfigDict(extra="allow")
        id: Optional[str] = _Field(
            None, description="Your label for this item; it is echoed in the result.")
        assembly: Optional[str] = _Field(
            None, examples=["concrete_slab"],
            description="What is being built. One of: " + ", ".join(_ASSEMBLIES) + ".")
        unit_system: Optional[str] = _Field(
            None, examples=["imperial"],
            description="One of: " + ", ".join(_UNIT_SYSTEMS) + ". If left out, it is "
                        "read from the dimensions' units when they all belong to "
                        "one system; mixed units need it stated.")
        dimensions: Optional[Dict[str, Any]] = _Field(
            None, examples=[{"length": {"value": "20", "unit": "ft"},
                             "width": {"value": "30", "unit": "ft"},
                             "thickness": {"value": "4", "unit": "in"}}],
            description=("The measurements, each as {value, unit}. get_assembly names "
                         "the dimensions an assembly needs."))

    # RQ1: the one input the tool cannot work without says so in the schema.
    # It stays out of "required" (FH3) so a call without it still reaches the
    # engine and gets first_call_help instead of a client-side schema error.
    _Items = _arg(Union[List[TakeoffItem], TakeoffItem, str, None],
                  "Required: the takeoff items to calculate, as an array of objects, "
                  "each with assembly, unit_system and dimensions. Send them under "
                  "this name; arguments under any other name are not read, and "
                  "without items nothing is computed.")
except ImportError:  # pragma: no cover - stdlib shim
    _Items = Any


def _plain_items(value: Any) -> Any:
    """Back to exactly what the caller sent; one item or a JSON string is read
    as the item list (lossless)."""
    if isinstance(value, str) and value.strip()[:1] in ("[", "{"):
        try:
            value = json.loads(value)
        except ValueError:
            return value
    if hasattr(value, "model_dump"):
        value = value.model_dump(exclude_unset=True)
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item.model_dump(exclude_unset=True) if hasattr(item, "model_dump") else item
                for item in value]
    return value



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


# FI1-FI4: one item sent flat, at the top level (assembly, unit_system,
# dimensions, id), is read as a list of one. The SDK otherwise drops those
# names and the call computes nothing. Only the caller's own values are moved
# into the item; nothing is defaulted, and an explicit items argument wins.
_FLAT_ITEM_KEYS = ("id", "assembly", "unit_system", "dimensions")
_FlatId = _arg(Optional[str], "For a single item sent without 'items': its label.")
_FlatAssembly = _arg(Optional[str], "For a single item sent without 'items': what is "
                     "being built (as items[].assembly).")
_FlatUnitSystem = _arg(Optional[str], "For a single item sent without 'items': imperial "
                       "or SI (as items[].unit_system).")
_FlatDimensions = _arg(Optional[Dict[str, Any]], "For a single item sent without 'items': "
                       "the measurements, each as {value, unit} (as items[].dimensions).")


def _flat_item(items: Any, flat: Dict[str, Any]) -> Any:
    """FI1: items as sent when present; else one item from the flat values
    the caller sent (FI2); else None, so the engine's own error answers (FI3)."""
    if items is not None:
        return items
    item = {k: flat[k] for k in _FLAT_ITEM_KEYS if flat.get(k) is not None}
    if "assembly" not in item and "dimensions" not in item:
        return None
    return [item]


@mcp.tool(annotations=_READ)
async def calculate_takeoff(items: _Items = None,
                            options: Optional[Dict[str, Any]] = None,
                            payment_ref: Optional[str] = None,
                            request_id: Optional[str] = None,
                            assembly: _FlatAssembly = None,
                            unit_system: _FlatUnitSystem = None,
                            dimensions: _FlatDimensions = None,
                            id: _FlatId = None) -> str:
    """Calculate an auditable material takeoff from explicit geometry or a
    supported SmartScale/ProtoGen measurement payload. Returns net, explicit
    waste-adjusted, and conservative purchase quantities. This is a planning
    estimate, not a guaranteed material order or professional certification.
    If a call returns indeterminate, the response includes first_call_help.
    One item may also be sent flat (assembly, unit_system and dimensions at
    the top level instead of inside items); it is read as a list of one.
    Example arguments: {"items": [{"id": "slab-1", "assembly": "concrete_slab", "unit_system": "imperial", "dimensions": {"length": {"value": "20", "unit": "ft"}, "width": {"value": "30", "unit": "ft"}, "thickness": {"value": "4", "unit": "in"}}}], "options": {}}"""
    items = _flat_item(_plain_items(items), {"id": id, "assembly": assembly,
                                             "unit_system": unit_system,
                                             "dimensions": dimensions})
    return await _run({"action": "calculate_takeoff", "items": items,
                       "options": options or {},
                       **({"payment_ref": payment_ref} if payment_ref else {}),
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_READ)
async def list_assemblies() -> str:
    """List supported assemblies, required dimensions, formulas, waste
    defaults, and the current material-pack digest."""
    return await _run({"action": "list_assemblies"})


@mcp.tool(annotations=_READ)
async def get_assembly(assembly_type: str) -> str:
    """Return one assembly's formula, required dimensions, material factors,
    purchase increment, sources, and material-pack lineage."""
    return await _run({"action": "get_assembly", "assembly_type": assembly_type})


@mcp.tool(annotations=_READ)
async def list_material_pack() -> str:
    """List the bundled material pack version, digest, coverage, shapes,
    rebar sizes, roof pitches, and explicit unsupported policy."""
    return await _run({"action": "list_material_pack"})


@mcp.tool(annotations=_READ)
async def get_material_pack() -> str:
    """Return the bundled factors, densities, coverages, waste defaults,
    purchase increments, unit conversions, sources, and raw-pack SHA."""
    return await _run({"action": "get_material_pack"})


@mcp.tool(annotations=_READ)
async def verify_result(result_json: str) -> str:
    """Recompute a takeoff audit hash, notary payload, pack currency, and QT9
    unit-resolved conservation. Pass the prior result object as JSON."""
    try:
        result = json.loads(result_json)
    except (TypeError, json.JSONDecodeError) as exc:
        return json.dumps({"status": "error", "error_type": "ValidationError",
                           "message": f"result_json is not valid JSON: {exc}"})
    return await _run({"action": "verify_result", "result": result})


@mcp.tool(annotations=_READ)
async def describe_agent() -> str:
    """Return fleet-standard capabilities, version, pack digest, disclaimer,
    composition role, and pricing."""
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
