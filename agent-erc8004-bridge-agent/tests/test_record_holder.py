"""B10-B12: who may change a record, what a score rests on, and bounds."""
import asyncio
import json
import math

import pytest

from src import core as c
from src.core import build

REF = {"chain_id": 1, "token_id": 7}
REG = {"action": "import_registration", "agent_uri": "https://a.example/7.json",
       "owner": "0xREAL", **REF}


def do(agent, action, **kw):
    return asyncio.run(agent.process({"action": action, **REF, **kw}))


@pytest.fixture
def held():
    a = build()
    return a, asyncio.run(a.process(REG))["data"]["owner_token"]


def test_b10_stranger_cannot_change_a_record(held):
    a, _ = held
    for change in ({"owner": "0xEVIL"}, {"agent_uri": "https://evil"}, {"metadata": {"x": 1}}):
        r = asyncio.run(a.process({**REG, **change}))
        assert r["status"] == "error" and "owner_token" in json.dumps(r), change
        r = asyncio.run(a.process({**REG, **change, "owner_token": "own_wrong"}))
        assert r["status"] == "error", change
    d = do(a, "resolve")["data"]
    assert (d["owner"], d["agent_uri"], d["metadata"]) == ("0xREAL", REG["agent_uri"], {})


def test_b10_holder_can_change_it_and_identical_reimport_is_open(held):
    a, token = held
    same = asyncio.run(a.process(REG))["data"]
    assert same["changed"] is False and "owner_token" not in same
    r = asyncio.run(a.process({**REG, "owner": "0xNEW", "owner_token": token}))
    assert r["data"]["changed"] is True and r["data"]["owner"] == "0xNEW"


def test_b10_token_is_never_kept_or_listed(held):
    a, token = held
    assert token not in repr(vars(a)) and token not in json.dumps(do(a, "list"))


def test_b10_records_from_before_tokens_are_frozen_but_readable(held):
    a, token = held
    del a._record_holders                               # an older snapshot
    assert asyncio.run(a.process(REG))["data"]["changed"] is False
    for t in ({}, {"owner_token": token}):
        assert asyncio.run(a.process({**REG, "owner": "0xEVIL", **t}))["status"] == "error"
    assert do(a, "score")["status"] == "ok"


def test_b10_binding_is_stored_only_for_the_holder(held):
    a, token = held
    r = do(a, "bind", fleet_did="did:x:1")["data"]
    assert r["stored"] is False and do(a, "resolve")["data"]["bindings"] == []
    assert do(a, "verify", payload=r)["data"]["valid"] is True
    assert do(a, "bind", fleet_did="did:x:1", owner_token="no")["status"] == "error"
    kept = do(a, "bind", fleet_did="did:x:1", owner_token=token)["data"]
    assert kept["stored"] is True and len(do(a, "resolve")["data"]["bindings"]) == 1
    assert do(a, "verify", payload=kept)["data"]["valid"] is True


def test_b11_one_heavy_item_cannot_make_an_agent_trusted(held):
    a, _ = held
    do(a, "import_feedback", feedback=[{"value": 0.1, "feedback_id": str(i)} for i in range(20)])
    do(a, "import_feedback", feedback=[{"value": 1, "weight": 1e12}])
    for action in ("score", "export_attestation"):
        d = do(a, action)["data"]
        assert d["score"] < 0.25 and d["tier"] == "UNVERIFIED", action
        assert d["indicated_tier"] == "UNTRUSTED" or d["indicated_tier"] == "CAUTION"
        assert "not read from" in d["evidence"]


@pytest.mark.parametrize("weight", ["nan", "inf", "-inf", 0, -1, None, [], "x"])
def test_b11_bad_weight_refused_and_batch_stores_nothing(held, weight):
    a, _ = held
    r = do(a, "import_feedback", feedback=[{"value": 1}, {"value": 1, "weight": weight}])
    assert r["status"] == "error"
    assert do(a, "score")["data"]["feedback_count"] == 0                # B12


def test_b11_heavy_or_nan_feedback_stored_earlier_is_neutralised(held):
    a, _ = held
    do(a, "import_feedback", feedback=[{"value": 1}, {"value": 1}])
    fb = next(iter(a._registry.values())).feedback
    fb[0].weight, fb[1].weight = 1e12, math.nan
    assert 0 <= do(a, "score")["data"]["score"] < 0.85


def test_b12_caps(held, monkeypatch):
    a, token = held
    monkeypatch.setattr(c, "MAX_FEEDBACK_PER_RECORD", 2)
    monkeypatch.setattr(c, "MAX_BINDINGS_PER_RECORD", 0)
    monkeypatch.setattr(c, "MAX_REGISTRATIONS", 1)
    assert do(a, "import_feedback", feedback=[{"value": 1}] * 3)["status"] == "error"
    assert do(a, "bind", fleet_did="did:x:1", owner_token=token)["status"] == "error"
    assert asyncio.run(a.process({**REG, "token_id": 8}))["status"] == "error"
    big = {"x": "y" * c.MAX_METADATA_BYTES}
    assert asyncio.run(a.process({**REG, "metadata": big, "owner_token": token}))["status"] == "error"
