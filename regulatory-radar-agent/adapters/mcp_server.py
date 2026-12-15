"""
MCP adapter for regulatory-radar-agent (CSRD/TNFD compliance-as-a-service).

One MCP tool per core action. Thin wrapper: all logic lives in src/core.py.
Runs with the official `mcp` SDK when installed; falls back to a stdlib shim
that keeps the tool functions importable/testable anywhere.
Run: python adapters/mcp_server.py            (smoke: describe + health)
     python adapters/mcp_server.py --serve    (stdio MCP server; needs `mcp`)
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
except ImportError:  # pragma: no cover - deploy-time dependency guard
    HAS_MCP = False

    class FastMCP:  # minimal shim: registers tools so smoke tests run stdlib-only
        def __init__(self, name: str, **kwargs):
            self.name, self.tools = name, {}

        def tool(self, *a, **k):
            def deco(fn):
                self.tools[fn.__name__] = fn
                fn.__mcp_annotations__ = k.get("annotations")
                return fn
            return deco

        def run(self):
            raise RuntimeError("`mcp` SDK not installed - pip install mcp")

from src.core import RegulatoryRadarCore

def _mk_mcp(name, description=""):
    """FastMCP compat across SDK versions (description -> instructions -> bare)."""
    try:
        return FastMCP(name, instructions=description)
    except TypeError:
        try:
            return FastMCP(name, description=description)
        except TypeError:
            return FastMCP(name)

mcp = _mk_mcp(
    "regulatory-radar-agent",
    description=(
        "California, US, and global climate compliance scans with "
        "source-linked deadlines."),
)
agent = RegulatoryRadarCore()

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

_JURISDICTIONS = ", ".join(item.value for item in _core.Jurisdiction)
_SECTORS = ", ".join(sorted(item.value for item in _core.Sector))
# RQ3: scan and monitor_changes compute nothing without a jurisdiction, so the
# schema says so. It stays out of "required" (FH3) so a call without it still
# reaches the engine and gets first_call_help instead of a client-side error.
_JURISDICTION_REQUIRED = (
    "Required: where the company operates. One of: " + _JURISDICTIONS + " "
    "(ca is Canada; use california for the US state). A US state or EU member "
    "state is read as us or eu. Without it nothing is computed.")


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
# build_evidence_pack fetches registry-owned official regulator pages (open
# world) and may persist a snapshot; it never deletes or overwrites user data.
_LIVE_WRITE = _ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                               idempotentHint=False, openWorldHint=True)


@mcp.tool(annotations=_READ)
async def scan_regulations(
        jurisdiction: _arg(Optional[str], _JURISDICTION_REQUIRED) = None,
        sector: _arg(Optional[str],
                     "Optional industry filter. One of: " + _SECTORS + ".") = None,
        query: _arg(Optional[str],
                    "Optional words to look for in rule names, descriptions and "
                    "requirements, for example: scope 3.") = None,
                           payment_ref: Optional[str] = None,
                           request_id: Optional[str] = None) -> str:
    """Scan a jurisdiction (e.g. EU, US, california, or CA for Canada), optionally
    filtered by sector and/or a free-text query over regulation names, descriptions
    and requirements.

    Returns regulations with urgency flags and effective dates. Price: $0.25
    per call after 10 free calls/day (100/month). Pay by card: the
    payment_required answer's pay_by_card line links a Stripe credit pack
    ($10, $25 or $100; one balance pays every Viridis tool), or buy a
    monthly seat at /seats. Also accepted: Base USDC at
    /x402/regulatory-radar/scan_regulations, or cash-fund payment_ref through
    escrow_checkout + confirm_escrow_funding.

    jurisdiction is one of eu, uk, us, california, ca (Canada), au, jp, sg,
    global. A US state or EU member state is read as us or eu and the response
    says so. sector is one of agriculture, consumer_goods, energy,
    financial_services, fisheries, forestry, manufacturing, technology.

    Example arguments: {"jurisdiction": "california", "sector": "energy"}"""
    return await _run({"action": "scan", "jurisdiction": jurisdiction or "",
                       "sector": sector,
                 **({"query": query} if query else {}),
                 **({"payment_ref": payment_ref} if payment_ref else {}),
                 **({"request_id": request_id}
                    if request_id is not None else {})})


@mcp.tool(annotations=_READ)
async def assess_compliance(company_name: str, sector: str, jurisdiction: str,
                      disclosures: Optional[List[str]] = None,
                      annual_revenue_usd: Optional[float] = None,
                      prior_year_revenue_usd: Optional[float] = None,
                      entity_profile: Optional[Dict[str, Any]] = None,
                      payment_ref: Optional[str] = None,
                      request_id: Optional[str] = None) -> str:
    """Screen a company's posture against applicable regulations.

    Returns compliance level, percentage, gaps, and remediation priorities.
    Gated obligations count only when their applicability is established from
    inputs. California SB 253 needs revenue over $1B in each of the two
    previous fiscal years (`annual_revenue_usd` = most recent year,
    `prior_year_revenue_usd` = the year before) and an `entity_profile` with
    entity_form (corporation|partnership|llc|other_business_entity),
    formed_under_us_law, does_business_in_california and exemption
    (none|tax_exempt_nonprofit|insurance|government_majority_owned|
    wholesale_electricity_only|payroll_only). Missing inputs list it under
    applicability_unconfirmed and the level is "undetermined", never
    "compliant". Screening only, not legal advice.

    Example arguments: {"company_name": "Acme Energy", "sector": "energy", "jurisdiction": "california", "annual_revenue_usd": 1500000000, "prior_year_revenue_usd": 1200000000, "entity_profile": {"entity_form": "corporation", "formed_under_us_law": true, "does_business_in_california": true, "exemption": "none"}}"""
    return await _run({"action": "assess", "company_name": company_name, "sector": sector,
                 "jurisdiction": jurisdiction, "disclosures": disclosures or [],
                 **({"annual_revenue_usd": annual_revenue_usd}
                    if annual_revenue_usd is not None else {}),
                 **({"prior_year_revenue_usd": prior_year_revenue_usd}
                    if prior_year_revenue_usd is not None else {}),
                 **({"entity_profile": entity_profile}
                    if entity_profile is not None else {}),
                 **({"payment_ref": payment_ref} if payment_ref else {}),
                 **({"request_id": request_id}
                    if request_id is not None else {})})


@mcp.tool(annotations=_READ)
async def monitor_changes(jurisdiction: _arg(Optional[str], _JURISDICTION_REQUIRED) = None,
                          since_days: int = 90,
                          topics: Optional[List[str]] = None,
                          payment_ref: Optional[str] = None,
                          request_id: Optional[str] = None) -> str:
    """Watch curated regulatory effective dates and deadlines in a bounded window.

    `since_days` controls both recently effective dates behind today and
    effective/deadline dates ahead of today. This is a source-linked watch
    over the curated Viridis dataset, not a live external regulatory feed.

    Example arguments: {"jurisdiction": "california"}"""
    return await _run({"action": "monitor_changes", "jurisdiction": jurisdiction,
                 "lookback_days": since_days, "topics": topics or [],
                 **({"payment_ref": payment_ref} if payment_ref else {}),
                 **({"request_id": request_id}
                    if request_id is not None else {})})


@mcp.tool(annotations=_LIVE_WRITE)
async def watch_changes(jurisdiction: Optional[str] = None,
                        topics: Optional[List[str]] = None,
                        since: int = 0,
                        max_age_hours: int = 24,
                        payment_ref: Optional[str] = None,
                        request_id: Optional[str] = None) -> str:
    """Poll for text changes on official regulator pages since your last poll.

    Radar Watch keeps a durable log of every detected change to the
    registry-owned official sources (SEC, European Commission, EFRAG, CARB).
    Pass the `cursor` from your previous answer as `since` to receive only
    what is new; 0 returns the whole log for your selection. Each change has
    the source, both text hashes, the detection time and a short diff
    excerpt. The answer lists exactly which sources were watched and when
    they were last retrieved, plus the curated deadline calendar. Sources are
    re-retrieved when the last sweep is older than `max_age_hours`. Call the
    `next_poll` from each answer as given: it keeps your jurisdiction, topics
    and max_age_hours with the new cursor. A source the last sweep could not
    retrieve is listed under could_not_check, never as "no change"; its change
    is logged when the page is next retrieved. A change is a text difference
    on an official page, not a legal determination.

    On the hosted server this tool comes with a monthly seat ($19 Starter
    Seat at /seats): it is not part of the free calls. Without a seat it can
    be paid per call ($0.25 over x402 at /x402/regulatory-radar/watch_changes),
    and monitor_changes lists the curated effective dates and deadlines on the
    free calls. Self-hosted, it runs without a seat.

    Example arguments: {"jurisdiction": "california", "since": 0}"""
    return await _run({"action": "watch_changes",
                       "jurisdiction": jurisdiction or "",
                       "topics": topics or [], "since": since,
                       "max_age_hours": max_age_hours,
                       **({"payment_ref": payment_ref} if payment_ref else {}),
                       **({"request_id": request_id}
                          if request_id is not None else {})})


@mcp.tool(annotations=_LIVE_WRITE)
async def build_evidence_pack(
    jurisdiction: str,
    topics: Optional[List[str]] = None,
    company_profile: Optional[Dict[str, Any]] = None,
    source_ids: Optional[List[str]] = None,
    since_days: int = 90,
    persist_snapshot: bool = True,
) -> str:
    """Build a live, source-hashed regulatory change evidence pack.

    Fetches only the product's registry-owned regulator URLs, reports source
    retrieval timestamps and SHA-256 hashes, distinguishes a first baseline
    from a detected change, emits a bounded text diff on later changes, and
    combines the evidence with a curated deadline calendar. Screening only;
    confirm legal applicability with the cited authority or qualified counsel.
    """
    return await _run({
        "action": "build_evidence_pack",
        "jurisdiction": jurisdiction,
        "topics": topics or [],
        "company_profile": company_profile or {},
        "source_ids": source_ids or [],
        "lookback_days": since_days,
        "persist_snapshot": persist_snapshot,
    })


@mcp.tool(annotations=_READ)
async def describe_agent() -> str:
    """Fleet-standard self-description: capabilities, inputs, outputs."""
    return json.dumps(agent.describe(), default=str, indent=2)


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

try:  # first-call starters: "use this server when" instructions + MCP prompts
    from fleet_utils.starters import apply_starters
except ImportError:  # pragma: no cover - adapter copied without fleet_utils
    def apply_starters(server, key):
        return 0
apply_starters(mcp, "regulatory-radar")


if __name__ == "__main__":
    if "--serve" in sys.argv:
        mcp.run()
    else:
        print(json.dumps(agent.describe(), default=str, indent=2))
        print(json.dumps(asyncio.run(agent.health()), default=str, indent=2))
