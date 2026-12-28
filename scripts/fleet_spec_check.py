#!/usr/bin/env python3
"""Daily spec check: do the hosted entry tools do what their listing says?

fleet_live_probe.py proves every server answers initialize and tools/list.
This goes one step further for the tools outside agents actually start with:
it reads each tool's own "Example arguments" from the live tools/list, checks
the example is also in the tool's input schema (what listing sites use to
build a sample call), then calls the tool once with exactly that example and
fails if the answer is an error. It also checks that a tool sold only with a
seat says so before an agent calls it.

Stdlib only. Identifies as viridis-fleet-probe, which the gateway keeps out
of outside-usage stats, with a fresh caller stamp on every run (SC6). Each run
makes one call per checked tool and never pays: no payment_ref is ever sent.
The hosted gate counts free calls per caller fingerprint (IP + User-Agent) and
always serves a NEW caller its first 3 calls, even after the day's shared
anonymous pool is spent. With one identity per day, a second run that day (the
10-minute retry, or a deploy paste) found the pool spent and its own first
calls used, and failed with payment_required although outside callers were
served. A fresh stamp per run makes every run see exactly what a new outside
caller sees, which is what the check is for.

Invariants (checked by scripts/test_fleet_spec_check.py):
  SC1 every tool in CHECKS is listed by its server, documents an example that
      parses as JSON, and (unless --allow-missing-schema-examples) carries
      that example in inputSchema.examples
  SC2 a tool call sends only the documented example, plus a fresh request_id
      when the schema has one; never payment_ref
  SC3 a call fails the check when isError is true or the body's top-level
      status is error/failed, or it is a 402/payment_required answer
  SC4 every tool in SEAT_ONLY says in its description that it is not part of
      the free calls, and the server instructions say so too
  SC5 exit code 0 iff every check passed; --no-calls runs SC1 and SC4 only
  SC6 each run calls as one fresh caller: a User-Agent that starts with the
      probe name and carries a stamp unique to the run, restored afterwards.
      A payment_required failure names the gate's free_refusal reason (own,
      month, pool or table) so a refusal says why. No free limit is relaxed
      and payment_required still fails the check.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fleet_live_probe  # noqa: E402
from fleet_live_probe import PROTOCOL, rpc  # noqa: E402

BASE = "https://mcp.viridisconservation.com"
CHECKS = {
    "ghg-ledger": ["calculate_inventory"],
    "quantity-takeoff": ["calculate_takeoff"],
    "regulatory-radar": ["scan_regulations", "monitor_changes", "assess_compliance"],
    "disclosure-compiler": ["compile_disclosure"],
    "taxcredit-engine": ["calculate_tax_credit"],
}
SEAT_ONLY = {"regulatory-radar": ["watch_changes"]}
SEAT_PHRASE = "not part of the free calls"
PROBE_NAME = "viridis-fleet-probe/1.0"


def run_user_agent() -> str:
    """SC6: one fresh caller identity per run, still marked as a probe."""
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    return (f"{PROBE_NAME} (+synthetic spec check; exclude from usage stats; "
            f"run {stamp})")


def documented_example(description: str):
    marker = "Example arguments:"
    at = (description or "").find(marker)
    if at < 0:
        return None
    text = description[at + len(marker):].lstrip()
    try:
        value, _ = json.JSONDecoder().raw_decode(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _body(result: dict):
    for item in result.get("content") or []:
        text = item.get("text")
        if not text:
            continue
        try:
            value = json.loads(text)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("result"), str):
            try:
                value = json.loads(value["result"])
            except ValueError:
                pass
        return value if isinstance(value, dict) else None
    return result.get("structuredContent")


def call_failure(result: dict):
    """SC3: the reason a tools/call answer counts as failed, or None."""
    if result.get("isError"):
        body = _body(result) or {}
        why = "isError: " + str(body.get("error_type") or body.get("message")
                                 or body.get("error") or "")[:160]
        if body.get("free_refusal"):                                     # SC6
            why += f" (free_refusal: {str(body['free_refusal'])[:20]})"
        return why
    body = _body(result) or {}
    if str(body.get("status", "")).lower() in ("error", "failed"):
        return "status error: " + str(body.get("error_type") or body.get("message"))[:160]
    if body.get("error_type") in ("payment_required", "seat_required"):
        why = body["error_type"]
        if body.get("free_refusal"):                                     # SC6
            why += f" (free_refusal: {str(body['free_refusal'])[:20]})"
        return why
    return None


def check_server(mount: str, tools_to_call, call: bool, need_schema_examples: bool,
                 base: str = BASE, transport=rpc) -> list:
    url = f"{base}/{mount}/mcp"
    out = []
    init = transport(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                           "params": {"protocolVersion": PROTOCOL, "capabilities": {},
                                      "clientInfo": {"name": "viridis-fleet-probe",
                                                     "version": "1.0"}}})
    if not init.get("ok"):
        return [(mount, "*", False, "initialize: " + str(init.get("error")))]
    sid = init.get("session")
    instructions = (init["msg"].get("result") or {}).get("instructions") or ""
    transport(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    tl = transport(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, sid)
    if not tl.get("ok"):
        return [(mount, "*", False, "tools/list: " + str(tl.get("error")))]
    listed = {t["name"]: t for t in (tl["msg"].get("result") or {}).get("tools", [])}

    for name in SEAT_ONLY.get(mount, []):                                    # SC4
        desc = (listed.get(name) or {}).get("description") or ""
        ok = name in listed and SEAT_PHRASE in desc and SEAT_PHRASE in instructions
        out.append((mount, name, ok, "seat-only wording present" if ok else
                    "description or server instructions do not say it is not part of the free calls"))

    for i, name in enumerate(tools_to_call):                                 # SC1
        tool = listed.get(name)
        if tool is None:
            out.append((mount, name, False, "not listed"))
            continue
        example = documented_example(tool.get("description") or "")
        if example is None:
            out.append((mount, name, False, "no documented example"))
            continue
        schema = tool.get("inputSchema") or {}
        if need_schema_examples and example not in (schema.get("examples") or []):
            out.append((mount, name, False, "example missing from inputSchema.examples"))
            continue
        if not call:
            out.append((mount, name, True, "listed with example"))
            continue
        args = dict(example)                                                 # SC2
        args.pop("payment_ref", None)
        if "request_id" in (schema.get("properties") or {}):
            args["request_id"] = f"spec-check-{time.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8]}"
        res = transport(url, {"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call",
                              "params": {"name": name, "arguments": args}}, sid, timeout=60)
        if not res.get("ok"):
            out.append((mount, name, False, "tools/call: " + str(res.get("error"))[:160]))
            continue
        why = call_failure((res["msg"] or {}).get("result") or {})
        out.append((mount, name, why is None, why or f"example ran ({res.get('ms')} ms)"))
    return out


def markdown(rows) -> str:
    lines = ["| server | tool | result | detail |", "|---|---|---|---|"]
    lines += [f"| {m} | {t} | {'PASS' if ok else 'FAIL'} | {d} |" for m, t, ok, d in rows]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--no-calls", action="store_true", help="list checks only (SC1, SC4)")
    ap.add_argument("--allow-missing-schema-examples", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = []
    saved_ua = fleet_live_probe.UA
    fleet_live_probe.UA = run_user_agent()                                   # SC6
    try:
        for mount in sorted(set(CHECKS) | set(SEAT_ONLY)):
            rows += check_server(mount, CHECKS.get(mount, []), not a.no_calls,
                                 not a.allow_missing_schema_examples, a.base)
    finally:
        fleet_live_probe.UA = saved_ua
    failed = [r for r in rows if not r[2]]
    print(json.dumps([dict(zip(("server", "tool", "ok", "detail"), r)) for r in rows], indent=2)
          if a.json else markdown(rows))
    print(f"\nSPEC CHECK: {len(rows) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0                                                # SC5


if __name__ == "__main__":
    sys.exit(main())
