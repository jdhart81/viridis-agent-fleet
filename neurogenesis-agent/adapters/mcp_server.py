"""
MCP adapter for neurogenesis-agent. One MCP tool per core action.
Thin wrapper — all logic lives in src/core.py (engine vendored in src/vg/).
"""
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    try:  # MCP SDK 2.x (serves 2026-07-28 and the handshake versions)
        from mcp.server.mcpserver import MCPServer as FastMCP
    except ModuleNotFoundError:  # MCP SDK 1.x
        from mcp.server.fastmcp import FastMCP
    HAS_MCP = True
except ImportError:  # pragma: no cover
    HAS_MCP = False

    class FastMCP:
        def __init__(self, name, **kw): self.name, self.tools = name, {}
        def tool(self, *a, **k):
            def deco(fn): self.tools[fn.__name__] = fn; return fn
            return deco
        def run(self): raise RuntimeError("`mcp` SDK not installed - pip install mcp")

from src.core import build


def _mk_mcp(name, description=""):
    try:
        return FastMCP(name, instructions=description)
    except TypeError:
        try:
            return FastMCP(name, description=description)
        except TypeError:
            return FastMCP(name)


mcp = _mk_mcp("neurogenesis-agent",
              description="Developmental agents for the agent economy: "
                          "create an agent from a digital genome, then evolve "
                          "it with evaluation results as selective pressure — "
                          "growth, pruning, safety axioms, and an append-only "
                          "developmental ledger. The brain mount certifies "
                          "what an agent IS; this grows what it BECOMES. "
                          "Wu Wei v2 routes work through reuse, rules, local, "
                          "tool, or cloud execution—or explicitly defers "
                          "low-value work—under hard quality and energy "
                          "contracts with hash-bound receipts.")
agent = build()


async def _run(payload: Dict[str, Any]) -> str:
    return json.dumps(await agent.process(payload), default=str, indent=2)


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


@mcp.tool(annotations=_WRITE)
async def create_agent(genome: Dict[str, Any],
                       request_id: Optional[str] = None) -> str:
    """Create a developmental agent from a digital genome:
    {agent_name, purpose, initial_nodes (unique, >=1), fitness_metrics
    (>=1), optional growth_rules / safety_axioms}. Returns agent_id +
    initial graph summary plus an owner_token (shown once) that
    delete_agent requires."""
    return await _run({"action": "create_agent", "genome": genome,
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_WRITE)
async def submit_evaluation(agent_id: str, evaluation: Dict[str, Any],
                            request_id: Optional[str] = None,
                            owner_token: Optional[str] = None) -> str:
    """Evolve an agent with one task outcome: {task_id, task_type,
    success_score in [0,1], optional accuracy/user_satisfaction/
    cost_efficiency/safety_score/notes/used_nodes/used_edges}. Success
    strengthens the used edges, failure weakens them; growth and pruning
    follow the genome's rules under its safety axioms (NG1). Returns the
    new developmental-ledger events. Pass the owner_token from create_agent
    to keep the agent yours: after its first use nobody else can change it."""
    return await _run({"action": "submit_evaluation", "agent_id": agent_id,
                       "evaluation": evaluation,
                       **({"owner_token": owner_token}
                          if owner_token is not None else {}),
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_READ)
async def get_agent(agent_id: str) -> str:
    """Full current state: genome, cognitive graph (nodes/edges with
    weights and trust), and summary counts."""
    return await _run({"action": "get_agent", "agent_id": agent_id})


@mcp.tool(annotations=_READ)
async def list_agents() -> str:
    """All developmental agents on this mount, with summary counts."""
    return await _run({"action": "list_agents"})


@mcp.tool(annotations=_WRITE)
async def best_next_steps(agent_id: str, from_node: str, limit: int = 3) -> str:
    """Routing recommendation: the strongest next cognitive steps from a
    given node, by learned edge weight and trust."""
    return await _run({"action": "best_next_steps", "agent_id": agent_id,
                       "from_node": from_node, "limit": limit})


@mcp.tool(annotations=_READ)
async def get_ledger(agent_id: str, limit: int = 100) -> str:
    """The append-only developmental ledger: every growth, pruning, and
    evaluation event with reasons (NG3 — returned verbatim)."""
    return await _run({"action": "get_ledger", "agent_id": agent_id,
                       "limit": limit})


@mcp.tool(annotations=_READ)
async def export_state(agent_id: str) -> str:
    """Portable state document for an agent (import_state recreates it
    anywhere — including a self-hosted verdigraph-neurogenesis)."""
    return await _run({"action": "export_state", "agent_id": agent_id})


@mcp.tool(annotations=_WRITE)
async def import_state(state: Dict[str, Any],
                       request_id: Optional[str] = None) -> str:
    """Recreate an agent from an export_state document."""
    return await _run({"action": "import_state", "state": state,
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_DESTRUCTIVE)
async def delete_agent(agent_id: str, owner_token: str,
                       request_id: Optional[str] = None) -> str:
    """Remove a developmental agent from this mount. Requires the owner's
    approval: the owner_token returned by create_agent or import_state."""
    return await _run({"action": "delete_agent", "agent_id": agent_id,
                       "owner_token": owner_token,
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_WRITE)
async def register_compute_profile(profile: Dict[str, Any],
                                   request_id: Optional[str] = None,
                                   owner_token: Optional[str] = None) -> str:
    """Register a caller-owned Wu Wei execution profile: reuse/cache,
    deterministic rule, local model, tool/workflow, or cloud model. Profiles
    can declare quality, reliability, capabilities, token costs, latency,
    locality, energy rates or average power, carbon intensity, and cache
    confidence/age. Routing never invents capacity or energy evidence. A new
    id returns an owner_token; changing that profile later needs it."""
    return await _run({"action": "register_compute_profile",
                       "profile": profile,
                       **({"owner_token": owner_token}
                          if owner_token is not None else {}),
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_READ)
async def route_task(task: Dict[str, Any],
                     request_id: Optional[str] = None,
                     profile_ids: Optional[List[str]] = None) -> str:
    """Choose the least-burden eligible route for a task. Hard constraints
    include quality, reliability, locality, capabilities, context, cost,
    latency, and energy. Optional baselines quantify predicted savings.
    Explicit allow_defer/value/urgency fields may produce a no-work decision;
    no result is then claimed. Returns a hash-bound decision receipt.
    Profiles on this server are shared: pass profile_ids to choose only among
    the ones you name.
    The task's label is id (task_id, as submit_evaluation names it, is read
    the same way). Example arguments: {"task": {"id": "t-1", "task_type":
    "analysis", "expected_input_tokens": 1200, "expected_output_tokens": 400,
    "min_quality": 0.7}}"""
    return await _run({"action": "route_task", "task": task,
                       **({"profile_ids": profile_ids}
                          if profile_ids is not None else {}),
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_WRITE)
async def record_route_outcome(decision_id: str, success_score: float,
                               actual_cost_usd: Optional[float] = None,
                               actual_latency_ms: Optional[float] = None,
                               actual_energy_wh: Optional[float] = None,
                               notes: str = "",
                               request_id: Optional[str] = None) -> str:
    """Attach one observed outcome to a Wu Wei decision. Actual cost,
    latency, and energy are optional and remain explicitly unknown when
    omitted. One append-only, hash-bound outcome is allowed per decision."""
    return await _run({
        "action": "record_route_outcome",
        "decision_id": decision_id,
        "success_score": success_score,
        "actual_cost_usd": actual_cost_usd,
        "actual_latency_ms": actual_latency_ms,
        "actual_energy_wh": actual_energy_wh,
        "notes": notes,
        **({"request_id": request_id} if request_id is not None else {}),
    })


@mcp.tool(annotations=_READ)
async def compute_efficiency_report(limit: int = 50) -> str:
    """Free read: decision/outcome receipts, route modes, compute avoided,
    predicted savings, predicted-vs-observed cost/latency/energy coverage,
    and Landauer-floor context. Estimates and observations stay distinct."""
    return await _run({"action": "compute_efficiency_report",
                       "limit": limit})


@mcp.tool(annotations=_READ)
async def describe_agent() -> str:
    """Return capabilities and input contract."""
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


if __name__ == "__main__":
    if "--serve" in sys.argv:
        mcp.run()
    else:
        print(json.dumps(agent.describe(), indent=2))
        print(json.dumps(asyncio.run(agent.health()), indent=2))
