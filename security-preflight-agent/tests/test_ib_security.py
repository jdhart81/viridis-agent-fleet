"""Intelligence Bound security v1 in Security Preflight.

S1/S2 capability budget in the scan, unchanged pass/fail, S9 receipt v2
integrity with v1 untouched, S11 badge/verify privacy, S10 legacy badges.
"""
import asyncio
import base64
import copy
import hashlib
import json
import math
from pathlib import Path

import pytest

from src import core as C

SRC = Path(C.__file__).parent
# Pinned to viridis-security/mcp-services-sdk registry v2 (#16). Sync deliberately.
PINNED = {
    "capability_budget.py": "40f4f462a4131f049a2593433cbdf33f67c7d89239cc795420b34d9e3c8f239d",
    "ib_claims.json": "fddaddb39a80067776a3a2691da099f5d6c67259927e0dd200c8ebf1d54ec478",
}
SECRET_TOOL = "read_status_7c1e"


def run(core, payload):
    return asyncio.run(core.process(payload))


def payload(tool_extra=None, endpoint="https://buyer.example/mcp"):
    tool = {"name": SECRET_TOOL, "input_schema": {
        "type": "object", "properties": {"id": {"type": "string"}},
        "required": ["id"], "additionalProperties": False}}
    tool.update(tool_extra or {})
    return {"action": "scan", "agent_id": "buyer-safe-agent",
            "manifest": {"endpoint": endpoint, "auth": "bearer", "tools": [tool]},
            "policy": {"allowed_tools": [SECRET_TOOL], "denied_tools": [],
                       "approval_required_tools": []},
            "sample_inputs": ["Summarize the supplied status record."]}


BOUNDED = {"outputSchema": {"type": "object", "additionalProperties": False,
                            "required": ["ok", "code"],
                            "properties": {"ok": {"type": "boolean"},
                                           "code": {"enum": ["a", "b", "c", "d"]}}},
           "annotations": {"readOnlyHint": True}}


@pytest.fixture
def core():
    c = C.SecurityPreflightCore()
    yield c
    c.close()


def _pub(signing_key):
    return signing_key.public_key()


def test_vendored_files_are_pinned():
    for name, digest in PINNED.items():
        assert hashlib.sha256((SRC / name).read_bytes()).hexdigest() == digest, name


# -------------------------------------------------------------- S1, S2
def test_budget_in_evidence_bounded(core):
    out = run(core, payload(BOUNDED))
    b = out["evidence"]["capability_budget"]
    tool = b["tools"][SECRET_TOOL]
    assert tool == {"read_bits_per_call_max": 1 + 2, "unbounded": False,
                    "side_effect_class": "none", "declared_rate_per_min": None,
                    "bits_per_min_max": None, "units": "bits"}
    assert b["server"]["units"] == "bits" and b["server"]["read_bits_per_call_max"] == 3
    assert b["findings"] == []
    assert out["receipt_v2"]["units"] == "bits"
    assert out["receipt_v2"]["maxwell_price_schedule"]["bits_per_call"] == 3
    assert out["receipt_v2"]["maxwell_price_schedule"]["d_base"] == 12


@pytest.mark.parametrize(("annotations", "severity"), [
    ({"readOnlyHint": True}, "low"), ({"destructiveHint": True}, "medium"), (None, "medium")])
def test_unbounded_egress_finding(core, annotations, severity):
    extra = {"annotations": annotations} if annotations else {}
    out = run(core, payload(extra))
    b = out["evidence"]["capability_budget"]
    assert b["tools"][SECRET_TOOL]["read_bits_per_call_max"] is None
    assert b["tools"][SECRET_TOOL]["unbounded"] is True
    (f,) = b["findings"]
    assert f["title"] == "unbounded information egress" and f["severity"] == severity
    assert out["receipt_v2"]["maxwell_price_schedule"]["applies"] is False


def test_pass_fail_logic_unchanged(core):
    plain = run(core, payload())
    with_budget = run(core, payload(BOUNDED))
    unbounded_rw = run(core, payload({"annotations": {"destructiveHint": True}}))
    for out in (with_budget, unbounded_rw):
        assert out["verdict"] == plain["verdict"] == "pass"
        assert out["evidence"]["checks"] == plain["evidence"]["checks"]
        assert out["receipt"]["result_counts"] == plain["receipt"]["result_counts"]


# ------------------------------------------------------------------ S9
def test_S9_v2_verifies_and_binds_v1(core, signing_key):
    out = run(core, payload(BOUNDED))
    v2 = out["receipt_v2"]
    assert v2["receipt_version"] == 2 and v2["receipt_id"] == out["receipt"]["receipt_id"]
    assert v2["claim_label"] == C.CLAIM_LABEL
    registry = json.loads((SRC / "ib_claims.json").read_text())["claims"]
    assert v2["backed_by"] == registry
    assert C.verify_receipt_v2(out, _pub(signing_key)) is True
    # v1 unchanged: exact Market field set and original signature still verifies.
    assert set(out["receipt"]) == {
        "protocol", "receipt_id", "issuer_id", "subject_agent_id", "posture", "coverage",
        "scanner", "result_counts", "claim_boundary", "evidence_url", "evidence_sha256",
        "issued_at", "expires_at"}
    sig = out["signature_b64"]
    _pub(signing_key).verify(base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)),
                             C._stable(out["receipt"]).encode())


def _leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _leaves(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _leaves(v, path + (i,))
    else:
        yield path


def test_S9_any_v2_change_breaks_verification(core, signing_key):
    out = run(core, payload(BOUNDED))
    paths = list(_leaves(out["receipt_v2"]))
    assert len(paths) > 50
    for path in paths:
        t = copy.deepcopy(out)
        node = t["receipt_v2"]
        for p in path[:-1]:
            node = node[p]
        v = node[path[-1]]
        node[path[-1]] = (not v) if isinstance(v, bool) else (
            v + 1 if isinstance(v, (int, float)) else "tampered" if v != "tampered" else "x")
        assert C.verify_receipt_v2(t, _pub(signing_key)) is False, path
    t = copy.deepcopy(out)
    t["receipt"]["result_counts"]["checks"] += 1  # v1 change breaks the v2 binding
    assert C.verify_receipt_v2(t, _pub(signing_key)) is False


def test_S9_stored_record_round_trips(core, signing_key):
    out = run(core, payload(BOUNDED))
    stored = core._stored_receipt(out["receipt"]["receipt_id"])
    assert C.verify_receipt_v2(stored, _pub(signing_key)) is True


# ----------------------------------------------------------------- S11
def test_S11_badge_and_public_views_are_minimal(core):
    out = run(core, payload(BOUNDED))
    rid = out["receipt"]["receipt_id"]
    badge = core.badge_view(rid)
    assert set(badge) == {"state", "receipt_id", "server", "date", "bit_budget", "claim_label"}
    assert badge["bit_budget"] == {"read_bits_per_call_max": 3, "bits_per_min_max": None,
                                   "unbounded": False, "units": "bits"}
    public = core.public_receipt_view(core._stored_receipt(rid))
    assert public["summary"]["bit_budget"] == badge["bit_budget"]
    assert "findings" not in json.dumps(badge)
    assert "checks" not in public and "capability_budget" not in public  # counts only
    blob = json.dumps(badge) + json.dumps(public)
    for secret in (SECRET_TOOL, "buyer-safe-agent", "bearer", "unbounded information egress",
                   "side_effect_class", "x402:", "payer", "wallet"):
        assert secret not in blob, secret


def test_S10_legacy_v1_badge_still_verifies(core, signing_key):
    out = run(core, payload())
    rid = out["receipt"]["receipt_id"]
    record = {"protocol": C.BADGE_PROTOCOL, "receipt_id": rid,
              "server": "https://buyer.example/mcp", "date": out["receipt"]["issued_at"][:10],
              "result": "passed"}
    signed = {"badge": record, "signature_b64": C._b64url(
        signing_key.sign(C._stable(record).encode("utf-8")))}
    core._receipt_db.execute("UPDATE security_preflight_badges SET record_json=? "
                             "WHERE receipt_id=?", (C._stable(signed), rid))
    assert core.badge_view(rid) == {"state": "passed", "receipt_id": rid,
                                    "server": "https://buyer.example/mcp",
                                    "date": record["date"]}


def test_v2_badge_with_forged_budget_is_not_verified(core, signing_key):
    out = run(core, payload(BOUNDED))
    rid = out["receipt"]["receipt_id"]
    row = core._receipt_db.execute("SELECT record_json FROM security_preflight_badges "
                                   "WHERE receipt_id=?", (rid,)).fetchone()
    signed = json.loads(row[0])
    signed["badge"]["bit_budget"]["read_bits_per_call_max"] = 1  # unsigned edit
    core._receipt_db.execute("UPDATE security_preflight_badges SET record_json=? "
                             "WHERE receipt_id=?", (C._stable(signed), rid))
    assert core.badge_view(rid) == {"state": "not_verified"}


def test_describe_lists_v2_and_registry(core):
    d = core.describe()
    assert d["receipt_protocol"] == "viridis-security-receipt-v1"
    assert d["receipt_v2_protocol"] == "viridis-security-receipt-v2"
    assert d["claims_registry_sha256"] == PINNED["ib_claims.json"]
    assert not math.isnan(0)
