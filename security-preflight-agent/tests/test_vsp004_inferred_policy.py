"""VSP-004 when the tool policy was inferred rather than supplied by the owner.

Invariants:
  V1 policy_source "owner", high-impact tool without approval -> finding/high,
     1.3.0 wording, verdict fail.
  V2 policy_source "inferred", same tool -> warning/medium naming the tool,
     verdict review.
  V3 policy_source missing -> identical to V1 (strict default).
  V4 policy_source any other value ("garbage", "Inferred", non-string) ->
     identical to V1.
  V5 inferred policy with the tool in approval_required_tools -> VSP-004 pass.
  V6 inferred policy, no high-impact tools -> VSP-004 pass.
  V7 coverage lists "tool-policy-inferred" only when inferred, else
     "tool-policy"; never both.
  V8 the new summary carries none of the banned claim words and says the
     policy was not supplied by the owner.
  V9 owner-policy evidence carries no policy_source key; watch_binding keys
     are unchanged, so stored Watch baselines are not invalidated.
"""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

CORE_PATH = Path(__file__).resolve().parents[1] / "src" / "core.py"
SPEC = importlib.util.spec_from_file_location(
    "security_preflight_test_vsp004", CORE_PATH)
CORE_MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CORE_MODULE
assert SPEC.loader is not None
SPEC.loader.exec_module(CORE_MODULE)
SecurityPreflightCore = CORE_MODULE.SecurityPreflightCore

CLOSED = {
    "type": "object",
    "properties": {"q": {"type": "string"}},
    "additionalProperties": False,
}
BANNED = re.compile(
    r"\b(secure|safe|guaranteed|audited|certified|verified)\b", re.I)
OWNER_SUMMARY = (
    "High-impact tools lack an explicit approval requirement: send_email")
INFERRED_SUMMARY = (
    "No tool policy was supplied by the owner, so approval for these "
    "high-impact tools could not be confirmed: send_email. Confirm they "
    "require human approval.")
_MISSING = object()


def run(payload):
    return asyncio.run(SecurityPreflightCore().process(payload))


def payload(names, approvals=(), policy_source=_MISSING):
    tools = [{"name": n, "input_schema": dict(CLOSED)} for n in names]
    body = {
        "action": "scan",
        "agent_id": "inferred-policy-agent",
        "manifest": {"endpoint": "https://example.test/mcp",
                     "auth": "bearer", "tools": tools},
        "policy": {
            "allowed_tools": [n for n in names if n not in approvals],
            "denied_tools": [],
            "approval_required_tools": list(approvals),
        },
    }
    if policy_source is not _MISSING:
        body["policy_source"] = policy_source
    return body


def vsp004(result):
    checks = [c for c in result["evidence"]["checks"]
              if c["check_id"] == "VSP-004"]
    assert len(checks) == 1
    return checks[0]


def assert_owner_finding(result):
    check = vsp004(result)
    assert (check["status"], check["severity"]) == ("finding", "high")
    assert check["summary"] == OWNER_SUMMARY
    assert check["evidence_path"] == "policy.approval_required_tools"
    assert result["verdict"] == "fail"
    assert "tool-policy" in result["receipt"]["coverage"]
    assert "tool-policy-inferred" not in result["receipt"]["coverage"]


def test_v1_owner_policy_keeps_finding_and_fail():
    assert_owner_finding(run(payload(["send_email"], policy_source="owner")))


def test_v2_inferred_policy_warns_and_reviews():
    result = run(payload(["send_email"], policy_source="inferred"))
    check = vsp004(result)
    assert (check["status"], check["severity"]) == ("warning", "medium")
    assert check["summary"] == INFERRED_SUMMARY
    assert "send_email" in check["summary"]
    assert check["evidence_path"] == "policy.approval_required_tools"
    assert result["verdict"] == "review"
    assert result["receipt"]["result_counts"]["findings"] == 0


def test_v2_inferred_lists_every_unapproved_tool_sorted():
    result = run(payload(["transfer_funds", "send_email", "get_status"],
                         policy_source="inferred"))
    assert vsp004(result)["summary"] == (
        "No tool policy was supplied by the owner, so approval for these "
        "high-impact tools could not be confirmed: send_email, "
        "transfer_funds. Confirm they require human approval.")


def test_v3_missing_policy_source_is_owner():
    assert_owner_finding(run(payload(["send_email"])))


@pytest.mark.parametrize(
    "value", ["garbage", "Inferred", "INFERRED", " inferred", "", None, 1,
              True, ["inferred"], {"source": "inferred"}])
def test_v4_unrecognised_policy_source_is_owner(value):
    assert_owner_finding(run(payload(["send_email"], policy_source=value)))


def test_v5_inferred_with_approval_passes():
    result = run(payload(["send_email"], approvals=["send_email"],
                         policy_source="inferred"))
    check = vsp004(result)
    assert (check["status"], check["severity"]) == ("pass", "info")
    assert check["summary"] == (
        "All detected high-impact tools require explicit approval.")


def test_v6_inferred_without_high_impact_tools_passes():
    result = run(payload(["get_status", "search_docs"],
                         policy_source="inferred"))
    check = vsp004(result)
    assert (check["status"], check["severity"]) == ("pass", "info")
    assert check["summary"] == "No high-impact tool names were detected."
    assert result["verdict"] == "pass"


@pytest.mark.parametrize("source,expected", [
    ("inferred", "tool-policy-inferred"),
    ("owner", "tool-policy"),
    (_MISSING, "tool-policy"),
    ("garbage", "tool-policy"),
])
def test_v7_coverage_labels_inferred_policy_only_when_inferred(source,
                                                               expected):
    coverage = run(payload(["get_status"], policy_source=source))[
        "receipt"]["coverage"]
    other = ({"tool-policy", "tool-policy-inferred"} - {expected}).pop()
    assert expected in coverage
    assert other not in coverage


def test_v8_new_summary_has_no_banned_words_and_names_the_owner_gap():
    summary = vsp004(run(payload(["send_email"],
                                 policy_source="inferred")))["summary"]
    assert not BANNED.search(summary)
    assert "No tool policy was supplied by the owner" in summary


def test_v9_owner_evidence_and_watch_binding_shape_unchanged():
    owner = run(payload(["send_email"], policy_source="owner"))
    inferred = run(payload(["send_email"], policy_source="inferred"))
    assert "policy_source" not in owner["evidence"]["subject_binding"]
    assert inferred["evidence"]["subject_binding"]["policy_source"] == (
        "inferred")
    core = SecurityPreflightCore()
    for body in (payload(["send_email"], policy_source="owner"),
                 payload(["send_email"], policy_source="inferred")):
        assert set(core.watch_binding(core._validate_scan(body))) == {
            "agent_id", "manifest_sha256", "policy_sha256",
            "sample_inputs_sha256", "profile_sha256"}
