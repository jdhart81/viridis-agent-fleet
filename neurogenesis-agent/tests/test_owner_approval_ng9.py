"""NG9: delete_agent needs the owner's token."""
import asyncio, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from src.core import build

GENOME = json.load(open(os.path.join(os.path.dirname(__file__), "fixture_genome.json")))


def call(core, body):
    return asyncio.run(core.process(body))


def create(core):
    r = call(core, {"action": "create_agent", "genome": GENOME})
    assert r["status"] == "ok", r
    return r["data"]


def test_create_returns_owner_token():
    d = create(build())
    assert d["owner_token"].startswith("own_")


def test_delete_refused_without_or_with_wrong_token():
    core = build(); d = create(core); other = create(core)
    for body in ({}, {"owner_token": ""}, {"owner_token": "own_x"},
                 {"owner_token": other["owner_token"]}):
        r = call(core, {"action": "delete_agent", "agent_id": d["agent_id"], **body})
        assert r["status"] == "error" and r["field"] == "owner_token", r
    assert call(core, {"action": "list_agents"})["data"]["count"] == 2


def test_delete_with_owner_token():
    core = build(); d = create(core)
    r = call(core, {"action": "delete_agent", "agent_id": d["agent_id"],
                    "owner_token": d["owner_token"]})
    assert r["data"]["deleted"] is True


def test_export_never_carries_the_token():
    core = build(); d = create(core)
    out = call(core, {"action": "export_state", "agent_id": d["agent_id"]})
    assert d["owner_token"] not in json.dumps(out, default=str)


def test_import_issues_a_fresh_token():
    core = build(); d = create(core)
    state = call(core, {"action": "export_state", "agent_id": d["agent_id"]})["data"]["state"]
    imp = call(core, {"action": "import_state", "state": state})["data"]
    assert imp["owner_token"] != d["owner_token"]
    r = call(core, {"action": "delete_agent", "agent_id": imp["agent_id"],
                    "owner_token": imp["owner_token"]})
    assert r["data"]["deleted"] is True


def test_legacy_agent_without_token_fails_closed():
    core = build(); d = create(core)
    core._owner_tokens.clear()
    r = call(core, {"action": "delete_agent", "agent_id": d["agent_id"],
                    "owner_token": d["owner_token"]})
    assert r["status"] == "error" and "predates" in r["message"]
