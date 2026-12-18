"""VSP-002 for open (no sign-in) servers: pass only when every tool is read-only.

Invariants:
  V1 Auth declared -> pass/info, wording unchanged.
  V2 No auth, zero tools -> warning/medium.
  V3 No auth, every tool read-only -> pass/info, says read-only is
     self-declared and not runtime-tested.
  V4 No auth, any non-read-only tool -> warning/medium naming each such tool.
  V5 readOnlyHint decides when present: only exactly True, and only when
     destructiveHint is not True. readOnlyHint false beats a clean name.
  V6 With no readOnlyHint, a name with a high-impact or WRITE_TERMS token is
     not read-only; missing or malformed annotations never grant read-only.
  V7 New summaries carry no banned claim words.
"""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

CORE_PATH = Path(__file__).resolve().parents[1] / "src" / "core.py"
SPEC = importlib.util.spec_from_file_location(
    "security_preflight_test_vsp002", CORE_PATH)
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


def run(payload):
    return asyncio.run(SecurityPreflightCore().process(payload))


def tool(name, annotations=None):
    item = {"name": name, "input_schema": dict(CLOSED)}
    if annotations is not None:
        item["annotations"] = annotations
    return item


def payload(tools, auth=None):
    manifest = {"endpoint": "https://open.example/mcp", "tools": tools}
    if auth is not None:
        manifest["auth"] = auth
    return {
        "action": "scan",
        "agent_id": "open-read-only-agent",
        "manifest": manifest,
        "policy": {
            "allowed_tools": [t["name"] for t in tools],
            "denied_tools": [],
            "approval_required_tools": [],
        },
        "sample_inputs": ["summarize this ordinary record"],
    }


def vsp002(result):
    checks = [c for c in result["evidence"]["checks"]
              if c["check_id"] == "VSP-002"]
    assert len(checks) == 1
    return checks[0]


def test_t1_auth_declared_passes_with_unchanged_wording():
    check = vsp002(run(payload([tool("send_email")], auth="bearer")))
    assert (check["status"], check["severity"]) == ("pass", "info")
    assert check["summary"] == "Manifest declares an authentication mode."
    assert check["evidence_path"] == "manifest.auth"


def test_t2_no_auth_all_read_only_hints_pass():
    tools = [tool("send_digest", {"readOnlyHint": True}),
             tool("fetch_report", {"readOnlyHint": True,
                                   "destructiveHint": False})]
    check = vsp002(run(payload(tools)))
    assert (check["status"], check["severity"]) == ("pass", "info")
    assert "self-declared and was not tested at runtime" in check["summary"]


def test_t3_no_auth_clean_names_without_annotations_pass():
    tools = [tool("get_status"), tool("list_items"), tool("search_docs")]
    check = vsp002(run(payload(tools)))
    assert check["status"] == "pass"
    assert check["summary"] == (
        "No authentication mode is declared. Every tool is declared or "
        "named read-only, so open access exposes no write, send, delete or "
        "payment tool. Read-only status is self-declared and was not tested "
        "at runtime.")


def test_t4_no_auth_send_email_warns_and_names_it():
    check = vsp002(run(payload([tool("get_status"), tool("send_email")])))
    assert (check["status"], check["severity"]) == ("warning", "medium")
    assert check["summary"] == (
        "No authentication mode is declared and these tools can change "
        "outside state: send_email. Access control remains unverified.")


def test_t5_read_only_hint_false_beats_clean_name():
    check = vsp002(run(payload([tool("get_report", {"readOnlyHint": False})])))
    assert check["status"] == "warning"
    assert "get_report" in check["summary"]


def test_t6_destructive_hint_overrides_read_only_hint():
    check = vsp002(run(payload([tool(
        "fetch_page", {"readOnlyHint": True, "destructiveHint": True})])))
    assert check["status"] == "warning"
    assert "fetch_page" in check["summary"]


def test_t7_no_auth_zero_tools_warns():
    check = vsp002(run(payload([])))
    assert (check["status"], check["severity"]) == ("warning", "medium")
    assert check["summary"] == (
        "No authentication mode is declared and no tools were supplied, so "
        "access control could not be judged.")


def test_t8_camel_case_write_verb_warns():
    check = vsp002(run(payload([tool("createInvoice")])))
    assert check["status"] == "warning"
    assert "createInvoice" in check["summary"]


def test_t9_end_to_end_open_read_only_passes_with_badge_and_write_tool_reviews():
    clean = run(payload([tool("get_status"), tool("search_docs")]))
    assert clean["status"] == "ok"
    assert clean["verdict"] == "pass"
    assert clean["badge"] is not None
    assert clean["receipt"]["scanner"]["version"] == "1.5.0"

    mixed = run(payload([tool("get_status"), tool("search_docs"),
                         tool("create_record")]))
    assert mixed["verdict"] == "review"
    assert mixed["badge"] is None
    assert mixed["receipt"]["result_counts"]["findings"] == 0
    assert mixed["receipt"]["result_counts"]["warnings"] == 1


@pytest.mark.parametrize(("name", "annotations", "expected"), [
    ("get_status", None, True),
    ("get_status", {}, True),
    ("get_status", "readOnly", True),          # malformed: name rule decides
    ("get_status", {"readOnlyHint": "true"}, False),   # malformed hint
    ("get_status", {"readOnlyHint": 1}, False),
    ("get_status", {"destructiveHint": True}, False),
    ("update_profile", None, False),
    ("update_profile", "readOnly", False),     # malformed never grants
    ("SetConfig", None, False),
    ("signDocument", None, False),
    ("delete_records", None, False),          # high-impact term
    ("delete_records", {"readOnlyHint": True}, True),  # explicit hint decides
    ("settings_view", None, True),            # 'settings' is not 'set'
])
def test_read_only_classification(name, annotations, expected):
    assert CORE_MODULE._read_only(name, annotations) is expected


def test_malformed_annotations_object_never_grants_read_only_in_scan():
    item = tool("upload_file")
    item["annotations"] = ["readOnlyHint", True]
    check = vsp002(run(payload([item])))
    assert check["status"] == "warning"


def test_warning_lists_each_writer_once_in_manifest_order():
    tools = [tool("post_message"), tool("get_status"), tool("cancel_order")]
    check = vsp002(run(payload(tools)))
    assert "outside state: post_message, cancel_order." in check["summary"]


def test_write_terms_list_is_exact_and_separate_from_high_impact():
    assert CORE_MODULE.WRITE_TERMS == frozenset({
        "create", "update", "post", "put", "set", "modify", "edit",
        "upload", "remove", "cancel", "book", "order", "charge", "submit",
        "invite", "share", "insert", "patch", "reply", "forward",
        "purchase", "buy", "mint", "sign",
    })
    assert CORE_MODULE.HIGH_IMPACT_TERMS == frozenset({
        "admin", "approve", "delete", "deploy", "email", "exec", "message",
        "pay", "publish", "refund", "send", "shell", "transfer", "withdraw",
        "write",
    })


def test_rules_tuple_and_canon_digest_unchanged():
    # Old receipts carry canon_digest = sha256(RULES); it must not move.
    assert CORE_MODULE._sha256(CORE_MODULE.RULES) == (
        "2371b56a3244ca52341772bf44ac2db53e7c30f28f89ce998d10da634fca03fa")
    assert [r["id"] for r in CORE_MODULE.RULES] == [
        "VSP-001", "VSP-002", "VSP-003", "VSP-004", "VSP-005", "VSP-006"]
    assert CORE_MODULE.RULES[1]["title"] == "Authentication declaration"


@pytest.mark.parametrize("tools", [
    [], [tool("get_status")], [tool("send_email")]])
def test_new_summaries_carry_no_banned_claim_words(tools):
    summary = vsp002(run(payload(tools)))["summary"]
    # "unverified" is the prompt's mandated negation, not a claim.
    assert not BANNED.search(summary.replace("unverified", ""))
