"""NG10 — route_task reads a task labelled task_id (submit_evaluation's name)
as its id, losslessly; an explicit id wins; nothing is invented."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from src.core import build

PROFILE = {"id": "mid-cloud", "kind": "model", "quality_score": 0.8,
           "cost_per_1k_input_tokens": 0.001,
           "cost_per_1k_output_tokens": 0.003,
           "latency_ms": 800, "max_context_tokens": 128000}
TASK = {"task_type": "analysis", "expected_input_tokens": 1200,
        "expected_output_tokens": 400, "min_quality": 0.7}


async def _core():
    core = build()
    r = await core.process({"action": "register_compute_profile",
                            "profile": dict(PROFILE)})
    assert r["status"] == "ok", r
    return core


@pytest.mark.asyncio
async def test_NG10_task_id_is_read_as_id():
    core = await _core()
    r = await core.process({"action": "route_task",
                            "task": {**TASK, "task_id": "job-7"}})
    assert r["status"] == "ok", r
    assert r["data"]["task_id"] == "job-7"


@pytest.mark.asyncio
async def test_NG10_alias_gives_same_decision_as_id():
    a = await (await _core()).process(
        {"action": "route_task", "task": {**TASK, "task_id": "job-7"}})
    b = await (await _core()).process(
        {"action": "route_task", "task": {**TASK, "id": "job-7"}})
    assert a["status"] == b["status"] == "ok"
    for k in ("task_id", "profile_id", "score", "total_burden",
              "estimated_cost"):
        assert a["data"][k] == b["data"][k], k


@pytest.mark.asyncio
async def test_NG10_explicit_id_wins():
    core = await _core()
    r = await core.process({"action": "route_task",
                            "task": {**TASK, "id": "real", "task_id": "other"}})
    assert r["status"] == "ok", r
    assert r["data"]["task_id"] == "real"


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [None, "", "  ", True])
async def test_NG10_no_label_still_refused_with_example(bad):
    core = await _core()
    task = dict(TASK)
    if bad is not None:
        task["task_id"] = bad
    r = await core.process({"action": "route_task", "task": task})
    assert r["status"] == "error"
    assert r["field"] == "task"
    assert '"id": "t-1"' in r["message"]


@pytest.mark.asyncio
async def test_NG10_error_example_routes():
    core = await _core()
    r = await core.process({"action": "route_task", "task": {}})
    assert r["status"] == "error"
    import json
    example = json.loads(r["message"].split("Example: ", 1)[1])
    ok = await core.process({"action": "route_task", **example})
    assert ok["status"] == "ok", ok
