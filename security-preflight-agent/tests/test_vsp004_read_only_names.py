"""VSP-004 when a high-impact name belongs to a tool that declares itself
read-only (1.5.0).

Invariants:
  R1 A tool whose name holds a high-impact word is skipped by VSP-004 only
     when readOnlyHint is exactly True, destructiveHint is not True,
     openWorldHint is not True, and the name does not start with an action
     word (send, delete, pay, ...).
  R2 Any other annotation shape (missing, malformed, readOnlyHint false or
     truthy-but-not-True, destructiveHint True, openWorldHint True) leaves
     1.4.0 behaviour unchanged: owner policy -> finding, inferred -> warning.
  R3 A name that starts with an action word keeps the check even when it
     declares read-only (send_email, sendEmail, delete_user).
  R4 With duplicate names, the tool is skipped only if every entry qualifies.
  R5 Every VSP-004 summary names the skipped tools, so the verdict shows it
     rests on the server's own declaration. No banned claim words.
  R6 The 1.4.0 summaries are byte-identical when nothing is skipped.
  R7 VSP-002 is unchanged by this rule.
  R8 Regression: on Fluxmail's public tools/list (names and hints only),
     get_email, get_email_body, list_send_as and preview_send are no longer
     flagged; send_feedback still is.
  R9 Scanner version is 1.5.0; exactly one VSP-004 result per scan when the
     policy names no unknown tools.
"""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

CORE_PATH = Path(__file__).resolve().parents[1] / "src" / "core.py"
SPEC = importlib.util.spec_from_file_location(
    "security_preflight_test_vsp004_ro", CORE_PATH)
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
RO = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}

# Fluxmail public tools/list, names and three hints only (read Dec 17, 2026).
FLUXMAIL = [
    ('send_feedback', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': True}),
    ('list_accounts', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('get_status', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('list_folders', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('create_folder', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('delete_folder', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('rename_folder', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('move_folder', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('list_labels', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('create_label', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('delete_label', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('list_send_as', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('list_emails', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('search_emails', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('list_emails_batch', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('search_emails_batch', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('get_email', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('get_email_body', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('get_thread', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('get_draft', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('create_draft', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('update_draft', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('delete_draft', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('preview_send', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('send_email', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': True}),
    ('list_scheduled_emails', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('get_delivery_operation', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}),
    ('cancel_scheduled_email', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('forward_email', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': True}),
    ('mark_emails_read', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('mark_emails_unread', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('star_emails', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('unstar_emails', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('archive_emails', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('move_emails', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('add_labels', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('remove_labels', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('trash_emails', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('restore_emails', {'readOnlyHint': False, 'destructiveHint': False, 'openWorldHint': False}),
    ('delete_emails', {'readOnlyHint': False, 'destructiveHint': True, 'openWorldHint': False}),
    ('download_attachment', {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False})
]


def run(body):
    return asyncio.run(SecurityPreflightCore().process(body))


def payload(tools, approvals=(), inferred=False, auth="bearer"):
    manifest_tools = []
    for name, hints in tools:
        tool = {"name": name, "input_schema": dict(CLOSED)}
        if hints is not None:
            tool["annotations"] = hints
        manifest_tools.append(tool)
    names = [n for n, _ in tools]
    body = {
        "action": "scan",
        "agent_id": "vsp004-read-only-agent",
        "manifest": {"endpoint": "https://example.test/mcp", "auth": auth,
                     "tools": manifest_tools},
        "policy": {
            "allowed_tools": [n for n in dict.fromkeys(names)
                              if n not in approvals],
            "denied_tools": [],
            "approval_required_tools": list(approvals),
        },
    }
    if inferred:
        body["policy_source"] = "inferred"
    return body


def vsp004(result):
    checks = [c for c in result["evidence"]["checks"]
              if c["check_id"] == "VSP-004"]
    assert len(checks) == 1
    return checks[0]


@pytest.mark.parametrize("inferred", [False, True])
def test_r1_declared_read_only_name_is_skipped(inferred):
    check = vsp004(run(payload([("get_email", RO)], inferred=inferred)))
    assert check["status"] == "pass"
    assert "get_email" in check["summary"]
    assert "declare themselves read-only" in check["summary"]


@pytest.mark.parametrize("hints", [
    None,
    "readOnlyHint",
    {},
    {"readOnlyHint": False},
    {"readOnlyHint": "true"},
    {"readOnlyHint": 1},
    {"readOnlyHint": True, "destructiveHint": True},
    {"readOnlyHint": True, "openWorldHint": True},
])
def test_r2_other_annotations_keep_1_4_0_behaviour(hints):
    owner = vsp004(run(payload([("get_email", hints)])))
    assert owner["status"] == "finding" and owner["severity"] == "high"
    assert owner["summary"] == (
        "High-impact tools lack an explicit approval requirement: get_email")
    inferred = vsp004(run(payload([("get_email", hints)], inferred=True)))
    assert inferred["status"] == "warning"
    assert inferred["severity"] == "medium"


def test_r1_missing_open_world_hint_still_qualifies():
    check = vsp004(run(payload([("get_email", {"readOnlyHint": True})])))
    assert check["status"] == "pass"


@pytest.mark.parametrize("name", [
    "send_email", "sendEmail", "SendMessage", "delete_user", "pay-invoice",
    "transfer", "write_file", "publish_post", "exec_shell",
])
def test_r3_leading_action_word_keeps_the_check(name):
    check = vsp004(run(payload([(name, RO)])))
    assert check["status"] == "finding"
    assert name in check["summary"]
    assert "declare themselves read-only" not in check["summary"]


def test_r4_duplicate_name_needs_every_entry_to_qualify():
    check = vsp004(run(payload(
        [("get_email", RO), ("get_email", {"readOnlyHint": False})])))
    assert check["status"] == "finding"
    both = vsp004(run(payload([("get_email", RO), ("get_email", RO)])))
    assert both["status"] == "pass"


def test_r5_summaries_name_skipped_tools_in_every_branch():
    finding = vsp004(run(payload([("get_email", RO), ("send_email", None)])))
    assert finding["status"] == "finding"
    assert finding["summary"] == (
        "High-impact tools lack an explicit approval requirement: "
        "send_email. Not counted, because they declare themselves "
        "read-only: get_email.")
    warning = vsp004(run(payload(
        [("get_email", RO), ("send_email", None)], inferred=True)))
    assert warning["summary"].endswith(
        "Confirm they require human approval. Not counted, because they "
        "declare themselves read-only: get_email.")
    approved = vsp004(run(payload(
        [("get_email", RO), ("send_email", None)],
        approvals=("send_email",))))
    assert approved["status"] == "pass"
    assert approved["summary"].startswith(
        "All detected high-impact tools require explicit approval.")
    assert "get_email" in approved["summary"]
    for check in (finding, warning, approved):
        assert not BANNED.search(check["summary"])


def test_r6_summaries_unchanged_without_skipped_tools():
    none = vsp004(run(payload([("list_items", RO)])))
    assert none["summary"] == "No high-impact tool names were detected."
    approved = vsp004(run(payload(
        [("send_email", None)], approvals=("send_email",))))
    assert approved["summary"] == (
        "All detected high-impact tools require explicit approval.")


def test_r6_approved_read_only_tool_is_not_listed_as_skipped():
    check = vsp004(run(payload([("get_email", RO)],
                               approvals=("get_email",))))
    assert check["status"] == "pass"
    assert check["summary"] == (
        "All detected high-impact tools require explicit approval.")


def test_r7_vsp002_unchanged():
    result = run(payload([("get_email", RO)], auth="none"))
    vsp002 = [c for c in result["evidence"]["checks"]
              if c["check_id"] == "VSP-002"]
    assert [c["status"] for c in vsp002] == ["pass"]
    writer = run(payload([("send_feedback", {"readOnlyHint": False})],
                         auth="none"))
    assert any(c["check_id"] == "VSP-002" and c["status"] == "warning"
               for c in writer["evidence"]["checks"])


def _gateway_policy(tools):
    approvals = [n for n, h in tools
                 if h.get("readOnlyHint") is not True
                 and h.get("destructiveHint") is True]
    return approvals


def test_r8_fluxmail_regression():
    approvals = _gateway_policy(FLUXMAIL)
    check = vsp004(run(payload(FLUXMAIL, approvals=approvals,
                               inferred=True)))
    assert check["status"] == "warning"
    flagged = check["summary"].split("could not be confirmed: ")[1]
    flagged = flagged.split(". Confirm")[0].split(", ")
    assert flagged == ["send_feedback"]
    for name in ("get_email", "get_email_body", "list_send_as",
                 "preview_send"):
        assert name in check["summary"].split("read-only: ")[1]


def test_r9_version():
    result = run(payload([("list_items", RO)]))
    assert result["receipt"]["scanner"]["version"] == "1.5.0"
