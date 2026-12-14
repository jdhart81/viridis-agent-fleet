#!/usr/bin/env python3
"""Weekly climate-rule check with Viridis Regulatory Radar (standard library only).

Calls the free monitor_changes tool for one or more jurisdictions, writes a
short Markdown summary a person can read, and marks what is new since the last
run. Made to run once a week from cron or GitHub Actions: four runs a month
per jurisdiction fit inside Radar's free tier (10 calls a day, 20 a month)
with no key or account.

    python3 radar_weekly_check.py --jurisdiction us --jurisdiction california \
        --sector energy --out radar-weekly.md --state .radar-weekly-state.json

WC1 FREE CALLS ONLY: one tools/call to monitor_changes per jurisdiction per
    run (plus one MCP initialize). It never calls watch_changes or any paid
    tool and sends no key, wallet or payment reference.
WC2 COUNTABLE, NOT IDENTIFYING: the client names itself
    (CLIENT_NAME/CLIENT_VERSION in clientInfo and the User-Agent) and sends
    nothing about the person or company running it.
WC3 NEW SINCE LAST RUN: an item is new when its (jurisdiction, regulation id,
    change type, key date) was not in the previous run's state file. The
    first run marks nothing new. The state file holds only those keys.
WC4 FAILS LOUDLY: a refused, malformed or unreachable answer is reported in
    the summary for that jurisdiction and the script exits 1, so a scheduled
    run shows as failed instead of silently reporting "no changes".
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

CLIENT_NAME = "viridis-radar-weekly-check"
CLIENT_VERSION = "1"
ENDPOINT = "https://mcp.viridisconservation.com/regulatory-radar/mcp"
BRIEF_BASE = "https://mcp.viridisconservation.com/radar/brief"
PROTOCOL = "2025-06-18"
JURISDICTIONS = ("eu", "uk", "us", "california", "ca", "au", "jp", "sg", "global")
SECTORS = ("all", "agriculture", "energy", "forestry", "fisheries", "manufacturing",
           "financial_services", "consumer_goods", "technology")
HEADERS = {"content-type": "application/json",
           "accept": "application/json, text/event-stream",
           "user-agent": f"{CLIENT_NAME}/{CLIENT_VERSION}"}


class RadarError(RuntimeError):
    pass


def _parse(body: bytes, content_type: str) -> dict:
    text = body.decode("utf-8", errors="replace")
    if "text/event-stream" in (content_type or ""):
        datas = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
        for data in reversed(datas):
            if data:
                return json.loads(data)
        raise RadarError("empty event stream")
    return json.loads(text)


def _post(endpoint: str, payload: dict, session: str | None, timeout: float):
    headers = dict(HEADERS)
    if session:
        headers["mcp-session-id"] = session
    request = urllib.request.Request(endpoint, data=json.dumps(payload).encode(),
                                     headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return (_parse(response.read(), response.headers.get("content-type", "")),
                response.headers.get("mcp-session-id"))


def monitor(endpoint: str, jurisdiction: str, since_days: int, timeout: float = 60.0) -> dict:
    """WC1: initialize, then one monitor_changes call. Returns the tool's JSON."""
    try:
        init, session = _post(endpoint, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": PROTOCOL, "capabilities": {},
                       "clientInfo": {"name": CLIENT_NAME, "version": CLIENT_VERSION}}},
            None, timeout)
        if "error" in init:
            raise RadarError(f"initialize refused: {init['error']}")
        if session:
            try:
                _post(endpoint, {"jsonrpc": "2.0", "method": "notifications/initialized"},
                      session, timeout)
            except Exception:
                pass
        answer, _ = _post(endpoint, {
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "monitor_changes",
                       "arguments": {"jurisdiction": jurisdiction, "since_days": since_days}}},
            session, timeout)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise RadarError(f"could not reach Regulatory Radar: {exc}") from exc
    if "error" in answer:
        raise RadarError(f"call refused: {answer['error'].get('message', answer['error'])}")
    result = answer.get("result") or {}
    if result.get("isError"):
        raise RadarError("call refused: " + " ".join(
            c.get("text", "") for c in result.get("content", []))[:300])
    data = result.get("structuredContent")
    if not isinstance(data, dict):
        texts = [c.get("text") for c in result.get("content", []) if c.get("type") == "text"]
        try:
            data = json.loads(texts[0]) if texts else None
        except ValueError:
            data = None
    if isinstance(data, dict) and isinstance(data.get("result"), dict) and "changes" not in data:
        data = data["result"]
    if not isinstance(data, dict) or not isinstance(data.get("changes"), list):
        raise RadarError("answer did not contain a change list")
    return data


def item_key(jurisdiction: str, change: dict) -> str:
    return "|".join(str(x) for x in (
        jurisdiction, change.get("regulation_id"), change.get("type"),
        (change.get("deadline") or change.get("effective_date") or "")[:10]))


def brief_url(jurisdiction: str, sector: str) -> str:
    return f"{BRIEF_BASE}/{jurisdiction}/{sector}"


def summarize(results: dict, previous: set | None, sector: str) -> tuple[str, set, int]:
    """WC3: (markdown, current keys, number new). previous None = first run."""
    lines = ["# Weekly climate-rule check", ""]
    keys: set = set()
    new_count = 0
    for jurisdiction, data in results.items():
        lines.append(f"## {jurisdiction.upper() if len(jurisdiction) <= 3 else jurisdiction.title()}")
        if isinstance(data, Exception):
            lines += [f"Check failed: {data}", ""]
            continue
        changes = data.get("changes") or []
        if not changes:
            lines.append("No effective dates or deadlines in the window.")
        for change in changes:
            key = item_key(jurisdiction, change)
            keys.add(key)
            is_new = previous is not None and key not in previous
            new_count += int(is_new)
            date = (change.get("deadline") or change.get("effective_date") or "")[:10]
            kind = str(change.get("type") or "").replace("_", " ")
            name = change.get("regulation_name") or change.get("regulation_id")
            source = change.get("source_url")
            lines.append(f"- {'**NEW** ' if is_new else ''}{date} {kind}: {name}"
                         + (f" ([source]({source}))" if source else ""))
        lines += ["", f"One-page brief to share: {brief_url(jurisdiction, sector)}", ""]
    lines += ["---",
              f"{new_count} new since the last run." if previous is not None
              else "First run: nothing is marked new yet.",
              "Screening with sources from Viridis Regulatory Radar, not a legal "
              "determination. Text changes on official regulator pages "
              "(watch_changes) need a seat: https://mcp.viridisconservation.com/seats"]
    return "\n".join(lines) + "\n", keys, new_count


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--jurisdiction", action="append", choices=JURISDICTIONS)
    parser.add_argument("--sector", default="all", choices=SECTORS,
                        help="only used for the brief link")
    parser.add_argument("--since-days", type=int, default=90)
    parser.add_argument("--out", default="radar-weekly.md")
    parser.add_argument("--state", default=".radar-weekly-state.json")
    parser.add_argument("--endpoint", default=os.environ.get("RADAR_MCP_ENDPOINT", ENDPOINT))
    args = parser.parse_args(argv)
    jurisdictions = list(dict.fromkeys(args.jurisdiction or ["us"]))

    results: dict = {}
    for jurisdiction in jurisdictions:
        try:
            results[jurisdiction] = monitor(args.endpoint, jurisdiction, args.since_days)
        except RadarError as exc:
            results[jurisdiction] = exc
    previous = None
    try:
        with open(args.state, encoding="utf-8") as fh:
            previous = set(json.load(fh).get("keys", []))
    except (OSError, ValueError):
        previous = None
    text, keys, new_count = summarize(results, previous, args.sector)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    failed = any(isinstance(v, Exception) for v in results.values())
    if not failed:
        with open(args.state, "w", encoding="utf-8") as fh:
            json.dump({"keys": sorted(keys)}, fh, indent=1)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(text)
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as fh:
            fh.write(f"new_count={new_count}\n")
    print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
