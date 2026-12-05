"""GJ1: root glama.json claims the open-source listing
glama.ai/mcp/servers/jdhart81/viridis-agent-fleet.

GJ1a valid JSON with Glama's server schema and only the documented keys.
GJ1b the maintainer is the repository owner's GitHub login.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_gj1_glama_json_claims_the_repo():
    data = json.loads((ROOT / "glama.json").read_text())
    assert data == {"$schema": "https://glama.ai/mcp/schemas/server.json",
                    "maintainers": ["jdhart81"]}
