"""E11: release/refund need the right party's approval token from open."""
import asyncio
import json

from src.core import build, FUNDED, RELEASED, REFUNDED


def run(c):
    return asyncio.run(c)


def opened(core, **kw):
    r = core.process_sync({"action": "open", "payer": "a", "payee": "b",
                           "amount_minor": 1000, **kw})
    assert r["status"] == "ok", r
    return r["data"]


def funded(core):
    d = opened(core)
    core.process_sync({"action": "fund", "escrow_id": d["escrow_id"]})
    return d


def test_open_returns_two_distinct_tokens():
    a = opened(build())["approvals"]
    assert a["release_token"].startswith("rel_")
    assert a["refund_token"].startswith("ref_")
    assert a["release_token"] != a["refund_token"]


def test_release_without_token_is_refused_and_state_unchanged():
    core = build(); d = funded(core)
    for bad in (None, "", "rel_wrong", d["approvals"]["refund_token"]):
        body = {"action": "release", "escrow_id": d["escrow_id"]}
        if bad is not None:
            body["approval_token"] = bad
        r = core.process_sync(body)
        assert r["status"] == "error" and r["field"] == "approval_token", r
    st = core.process_sync({"action": "status", "escrow_id": d["escrow_id"]})
    assert st["data"]["state"] == FUNDED


def test_release_with_payer_token():
    core = build(); d = funded(core)
    r = core.process_sync({"action": "release", "escrow_id": d["escrow_id"],
                           "approval_token": d["approvals"]["release_token"]})
    assert r["data"]["state"] == RELEASED


def test_refund_needs_payee_token_not_release_token():
    core = build(); d = funded(core)
    r = core.process_sync({"action": "refund", "escrow_id": d["escrow_id"],
                           "approval_token": d["approvals"]["release_token"]})
    assert r["status"] == "error"
    r = core.process_sync({"action": "refund", "escrow_id": d["escrow_id"],
                           "approval_token": d["approvals"]["refund_token"]})
    assert r["data"]["state"] == REFUNDED


def test_tokens_never_leak_through_reads():
    core = build(); d = funded(core)
    tokens = list(d["approvals"].values())[:2]
    outs = [core.process_sync({"action": a, "escrow_id": d["escrow_id"]})
            for a in ("status", "verify_audit")]
    outs.append(core.process_sync({"action": "list"}))
    blob = json.dumps(outs, default=str)
    for t in tokens:
        assert t not in blob


def test_open_ref_replay_returns_same_tokens():
    core = build()
    first = opened(core, open_ref="job-1")["approvals"]
    again = opened(core, open_ref="job-1")["approvals"]
    assert first["release_token"] == again["release_token"]


def test_system_sentinel_only_in_process():
    core = build(); d = funded(core)
    spoof = core.process_sync({"action": "release", "escrow_id": d["escrow_id"],
                               "_authority": "SYSTEM"})
    assert spoof["status"] == "error"
    ok = core.process_sync({"action": "release", "escrow_id": d["escrow_id"],
                            "_authority": core.SYSTEM})
    assert ok["data"]["state"] == RELEASED


def test_legacy_escrow_without_tokens_fails_closed():
    core = build(); d = funded(core)
    esc = core._escrows[d["escrow_id"]]
    esc.release_token = esc.refund_token = None
    r = core.process_sync({"action": "release", "escrow_id": d["escrow_id"],
                           "approval_token": d["approvals"]["release_token"]})
    assert r["status"] == "error" and "before approvals" in r["message"]
