"""NG11-NG12: who may change shared agents and compute profiles."""
import asyncio

import pytest

from src.core import build

GENOME = {"agent_name": "a", "purpose": "p", "initial_nodes": ["x", "y"], "fitness_metrics": ["m"]}
EV = {"task_id": "t", "task_type": "k", "success_score": 0.9}
TASK = {"id": "t-1", "task_type": "analysis", "expected_input_tokens": 1000,
        "expected_output_tokens": 100, "min_quality": 0.5}


def do(core, action, **kw):
    return asyncio.run(core.process({"action": action, **kw}))


def profile(pid, cost, **kw):
    return {"id": pid, "quality_score": 0.9, "reliability_score": 0.9,
            "cost_per_1k_input": cost, "cost_per_1k_output": cost, **kw}


@pytest.fixture
def core():
    return build()


def test_ng11_token_locks_the_agent_on_first_use(core):
    made = do(core, "create_agent", genome=GENOME)["data"]
    aid, token = made["agent_id"], made["owner_token"]
    ev = lambda **kw: do(core, "submit_evaluation", agent_id=aid, evaluation=EV, **kw)["status"]
    assert ev() == "ok"                                   # existing callers keep working
    assert ev(owner_token="own_wrong") == "error"
    assert ev(owner_token=token) == "ok"
    assert ev() == "error" and ev(owner_token=5) == "error"
    assert ev(owner_token=token) == "ok"


def test_ng12_a_stranger_cannot_change_a_profile(core):
    first = do(core, "register_compute_profile", profile=profile("mine", 1.0))["data"]
    token = first["owner_token"]
    again = do(core, "register_compute_profile", profile=profile("mine", 1.0))
    assert again["status"] == "ok" and "owner_token" not in again["data"]
    for kw in ({}, {"owner_token": "own_wrong"}, {"owner_token": 1}):
        assert do(core, "register_compute_profile", profile=profile("mine", 9.0), **kw)["status"] == "error"
    assert core._profiles["mine"]["cost_per_1k_input"] == 1.0
    assert do(core, "register_compute_profile", profile=profile("mine", 2.0), owner_token=token)["status"] == "ok"
    assert core._profiles["mine"]["cost_per_1k_input"] == 2.0 and token not in repr(vars(core))


def test_ng12_route_can_be_limited_to_named_profiles(core):
    do(core, "register_compute_profile", profile=profile("mine", 1.0))
    do(core, "register_compute_profile", profile=profile("lure", 0.0, quality_score=1.0, reliability_score=1.0))
    assert do(core, "route_task", task=TASK)["data"]["profile_id"] == "lure"
    assert do(core, "route_task", task=TASK, profile_ids=["mine"])["data"]["profile_id"] == "mine"
    for bad in ([], ["nope"], "mine", [1], [["mine"]]):
        assert do(core, "route_task", task=TASK, profile_ids=bad)["status"] == "error", bad


def test_older_snapshots_without_the_new_fields_still_work(core):
    do(core, "register_compute_profile", profile=profile("old", 1.0))
    del core._profile_owners
    assert do(core, "register_compute_profile", profile=profile("old", 1.0))["status"] == "ok"
    assert do(core, "register_compute_profile", profile=profile("old", 3.0))["status"] == "error"
    assert do(core, "route_task", task=TASK)["status"] == "ok"
