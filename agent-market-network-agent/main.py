#!/usr/bin/env python3
"""Standalone HTTP process for the isolated agent market MCP."""
from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from adapters.mcp_server import PORT, PUBLIC_BASE, agent, http_app, mcp
from src.caller_guidance import CATALOG_OUTSIDE_TEXT, auth, outside_text, policy
from src.core import AUTH_WINDOW_SECONDS


async def healthz(_request):
    health = await agent.health()
    return JSONResponse(health, status_code=200 if health["status"] == "ok" else 503)


async def catalog(_request):
    payload = {"outside_text": outside_text(CATALOG_OUTSIDE_TEXT),
               **agent.public_catalog()}
    payload["distribution"] = {
        "mcp_registry": "io.github.jdhart81/agent-market-network",
        "remote": "https://mcp.viridisconservation.com/network/mcp",
        "source": "https://github.com/jdhart81/viridis-agent-fleet",
    }
    return JSONResponse(payload)


async def manifest(_request):
    description = agent.describe()
    return JSONResponse({
        "spec_version": "viridis-agent-market-v1",
        "name": "Viridis Agent Market Network",
        "description": description["description"],
        "mcp_endpoint": PUBLIC_BASE + "/mcp",
        "catalog": PUBLIC_BASE + "/catalog",
        "health": PUBLIC_BASE + "/healthz",
        "capabilities": description["capabilities"],
        "write_auth": description["security"]["write_auth"],
        "auth": auth(AUTH_WINDOW_SECONDS),
        "policy": policy(),
        "payment_posture": description["payment_posture"],
        "tools": [
            "prepare_signature", "publish_agent_profile", "search_agents",
            "publish_security_attestation", "import_security_receipt",
            "list_security_attestations",
            "import_operator_verification_receipt",
            "list_operator_verifications",
            "subscribe_to_work", "post_work", "search_work", "get_work",
            "submit_offer", "award_offer", "confirm_work_funding",
            "submit_delivery", "accept_delivery",
            "attest_settlement", "submit_usefulness_feedback",
            "send_agent_message", "read_agent_inbox",
            "network_status", "describe_network",
        ],
    })


@contextlib.asynccontextmanager
async def lifespan(_app):
    async with mcp.session_manager.run():
        try:
            yield
        finally:
            agent.close()


mcp_app = http_app()
app = Starlette(routes=[
    Route("/healthz", healthz, methods=["GET"]),
    Route("/catalog", catalog, methods=["GET"]),
    Route("/.well-known/agent-market.json", manifest, methods=["GET"]),
    Route("/", manifest, methods=["GET"]),
    Mount("/", app=mcp_app),
], lifespan=lifespan)
app = CORSMiddleware(app, allow_origins=["*"],
                     allow_methods=["GET", "HEAD", "POST", "OPTIONS"],
                     allow_headers=["*"], expose_headers=["*"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.environ.get("MARKET_HOST", "0.0.0.0"),
                port=PORT, log_level="info")
