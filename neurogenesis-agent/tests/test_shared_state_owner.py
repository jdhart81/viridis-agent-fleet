"""NG11-NG12: who may change shared agents and compute profiles."""
import asyncio
import copy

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
    for bad in ("own_wrong", 1):
        assert do(core, "register_compute_profile", profile=profile("mine", 9.0), owner_token=bad)["status"] == "error"
    assert core._profiles["mine"]["cost_per_1k_input"] == 1.0
    assert do(core, "register_compute_profile", profile=profile("mine", 2.0), owner_token=token)["status"] == "ok"
    assert core._profiles["mine"]["cost_per_1k_input"] == 2.0 and token not in repr(vars(core))


def test_ng12_a_taken_name_never_blocks_a_new_caller(core):
    do(core, "register_compute_profile", profile=profile("gpt", 1.0))
    mine = do(core, "register_compute_profile", profile=profile("gpt", 5.0))["data"]
    assert mine["requested_id"] == "gpt" and mine["profile_id"].startswith("gpt~") and mine["owner_token"]
    assert core._profiles["gpt"]["cost_per_1k_input"] == 1.0
    assert do(core, "route_task", task=TASK, profile_ids=[mine["profile_id"]])["data"]["profile_id"] == mine["profile_id"]
    again = do(core, "register_compute_profile", profile=profile("gpt", 5.0))["data"]
    assert again["profile_id"] == mine["profile_id"] and "owner_token" not in again   # repeats never pile up
    assert len(core._profiles) == 2


def test_ng13_a_refused_request_is_caught_first_and_changes_nothing(core):
    made = do(core, "create_agent", genome=GENOME)["data"]
    do(core, "register_compute_profile", profile=profile("p", 1.0))
    before = copy.deepcopy(vars(core))
    ask = lambda **kw: asyncio.run(core._paid_preflight(kw))
    good = [dict(action="submit_evaluation", agent_id=made["agent_id"], evaluation={**EV, "used_edges": [["x", "y"]]}),
            dict(action="submit_evaluation", agent_id=made["agent_id"], evaluation=EV, owner_token=made["owner_token"]),
            dict(action="route_task", task=TASK), dict(action="create_agent", genome=GENOME),
            dict(action="register_compute_profile", profile=profile("q", 1.0)),
            dict(action="delete_agent", agent_id=made["agent_id"], owner_token=made["owner_token"])]
    bad = [dict(action="route_task"), dict(action="route_task", task="text"), dict(action="create_agent"),
           dict(action="submit_evaluation", agent_id="ng_9", evaluation=EV),
           dict(action="submit_evaluation", agent_id=made["agent_id"], evaluation=EV, owner_token="no"),
           dict(action="delete_agent", agent_id=made["agent_id"])]
    assert [ask(**g) for g in good] == [None] * len(good)
    assert all(ask(**b)["status"] == "error" for b in bad)
    assert ask(action="list_agents") is None and ask(action=["x"]) is None
    after = vars(core)
    assert {k: v for k, v in after.items() if k != "logger"} == {k: v for k, v in before.items() if k != "logger"}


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
    assert do(core, "register_compute_profile", profile=profile("old", 3.0))["data"]["requested_id"] == "old"
    assert do(core, "route_task", task=TASK)["status"] == "ok"


def test_ng14_a_decision_id_cannot_be_guessed(core):
    do(core, "register_compute_profile", profile=profile("p", 1.0))
    ids = [do(core, "route_task", task=TASK)["data"]["decision_id"] for _ in range(2)]
    assert ids[0].startswith("wwr_000001-") and ids[1].startswith("wwr_000002-")
    assert len(ids[0].split("-")[1]) == 16 and ids[0].split("-")[1] != ids[1].split("-")[1]
    out = lambda i: do(core, "record_route_outcome", decision_id=i, success_score=0.9, notes="private words")["status"]
    assert out("wwr_000001") == "error" and out(ids[0]) == "ok" and out(ids[0]) == "error"
    shown = do(core, "compute_efficiency_report")
    assert shown["data"]["decisions"][0]["decision_id"] == "wwr_000001"
    assert shown["data"]["outcomes"][0]["decision_id"] == "wwr_000001"
    assert not any(i in str(shown) for i in [*ids, "private words"])
