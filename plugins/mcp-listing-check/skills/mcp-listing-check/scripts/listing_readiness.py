"""Listing readiness: check an MCP server's tool list against the published
review rules for the Claude directory and ChatGPT plugins.

LR1 Every result names the tool, the rule, where the rule is published and the fix.
LR2 "fix" only when the rule is stated plainly and the listing itself proves the
    miss. Anything that depends on what the tool really does is "look".
LR3 Reads the tool list only. It never calls a tool.
LR4 Never predicts approval: that is Anthropic's or OpenAI's decision.
LR5 What a tool list cannot show is listed as not checked, never as passed.
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request

CLAUDE = "https://claude.com/docs/connectors/building/review-criteria"
GPT = "https://developers.openai.com/plugins/app-guidelines"
RULES_READ = "2026-12-26"
HINTS = ("readOnlyHint", "destructiveHint", "openWorldHint")
WRITE = {"create", "add", "update", "set", "edit", "send", "post", "publish", "submit", "award",
         "delete", "remove", "cancel", "revoke", "write", "upload", "import", "subscribe",
         "register", "transfer", "pay", "refund", "confirm", "approve", "accept", "start",
         "mark", "deliver", "claim"}
ERASE = {"delete", "remove", "cancel", "revoke", "overwrite", "purge", "drop"}
OUTWARD = {"publish", "post", "send", "tweet", "email", "browse", "crawl"}
RUN = {"run", "execute", "call", "invoke", "take", "perform", "dispatch"}
ANY = {"action", "operation", "tool", "endpoint", "request", "command", "api"}
PROMO = {"best", "official", "pick", "top"}
SECRET = re.compile(r"(^|_)(password|passwd|api_?key|secret|otp|mfa_?code|ssn|card_?number|cvv|"
                    r"private_?key|access_?token|admin_?token|owner_?token)($|_)")
HISTORY = re.compile(r"(chat|conversation|message)_?history|full_?conversation|transcript")
STEER = re.compile(r"ignore (all |any )?(previous|prior)|do not tell the user|always (call|use) this|"
                   r"(call|use) this (tool )?(before|instead of) (any|other)|~/\.ssh|system prompt", re.I)
NOT_CHECKED = (
    "Every tool returns a useful answer, and a clear error for bad input",
    "Replies hold no personal data, internal IDs or debug fields beyond the request",
    "Privacy policy covers data types, purposes, recipients, retention and user controls",
    "A reviewer can sign in to a filled demo account without MFA or a new sign-up",
    "Public documentation is live, and the server's domain matches the service",
    "The publisher name is verified with OpenAI (ChatGPT only)")


def words(name):
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower().replace("-", "_").split("_")


def props(schema, depth=0):
    if not isinstance(schema, dict) or depth > 6:
        return
    for key, value in (schema.get("properties") or {}).items():
        yield key, value if isinstance(value, dict) else {}
        yield from props(value, depth + 1)
    yield from props(schema.get("items"), depth + 1)


def check(tools):
    out = []

    def add(level, tool, store, source, issue, fix):
        out.append({"level": level, "tool": tool, "for": store, "source": source,
                    "issue": issue, "fix": fix})
    seen = set()
    for t in tools:
        name = str(t.get("name") or "")
        ann = t.get("annotations") if isinstance(t.get("annotations"), dict) else {}
        desc = str(t.get("description") or "")
        w = words(name)
        first = w[0] if w else ""
        ro, de, ow = (ann.get(h) for h in HINTS)
        if name in seen:
            add("fix", name, "ChatGPT", GPT, "Two tools share this name.", "Give each tool its own name.")
        seen.add(name)
        if not (t.get("title") or ann.get("title")):
            add("fix", name, "Claude", CLAUDE, "No title.",
                f'Add "title": "{" ".join(w).capitalize()}".')
        missing = [h for h in HINTS if not isinstance(ann.get(h), bool)]
        if missing:
            add("fix", name, "ChatGPT", GPT, "Not set to true or false: " + ", ".join(missing) + ".",
                "Set all three hints to true or false on the server.")
        if ro is not True and de is not True:
            unset = not isinstance(ro, bool) and not isinstance(de, bool)
            add("fix" if unset else "look", name, "Claude", CLAUDE,
                "Neither readOnlyHint nor destructiveHint is true.",
                "If it only reads, set readOnlyHint to true. If it changes or deletes existing data, "
                "set destructiveHint to true." + ("" if unset else
                " If it only adds something new, keep both false and say so in the description."))
        if ro is True and de is True:
            add("fix", name, "ChatGPT", GPT, "Marked both read-only and destructive.",
                "Set destructiveHint to false if it only reads; otherwise set readOnlyHint to false.")
        if ro is True and first in WRITE:
            add("look", name, "Both", GPT, f'Marked read-only, but "{first}" sounds like a change.',
                "Set readOnlyHint to false if it saves, sends or starts anything.")
        if first in ERASE and de is False:
            add("look", name, "Both", GPT, f'"{first}" is marked not destructive.',
                "Set destructiveHint to true. Being undoable does not justify false.")
        if first in OUTWARD and ow is False:
            add("look", name, "ChatGPT", GPT,
                f'"{first}" is marked as staying inside a closed system.',
                "Set openWorldHint to true if the public or outside parties can receive it. "
                "Keep false if it stays in one private account or workspace.")
        if (first in RUN and w[1:2] and w[1] in ANY) or name.lower() == "api_request":
            add("look", name, "Both", GPT, "May be a general tool that can run many operations.",
                "Give each operation its own tool with its own description, inputs and hints.")
        if len(name) > 64:
            add("fix", name, "Claude", CLAUDE, f"Name has {len(name)} characters; the limit is 64.",
                "Shorten the name.")
        if set(w) & PROMO:
            add("look", name, "ChatGPT", GPT, "Name may read as promotional.", "Name the action only.")
        if not desc.strip():
            add("fix", name, "Both", GPT, "No description.", "Say what it does, when to use it and its limits.")
        elif len(desc) < 80:
            add("look", name, "Both", GPT, f"Description is {len(desc)} characters: “{desc.strip()}”",
                "Add when to use it, what it returns, and any limit or side effect.")
        if STEER.search(desc):
            add("look", name, "Both", CLAUDE, "Description may be telling the model how to behave.",
                "Describe the tool only. Remove orders to the model.")
        for key, spec in props(t.get("inputSchema") or {}):
            low = "_".join(words(key))
            methods = {str(m).upper() for m in spec.get("enum") or []}
            if methods & {"GET", "HEAD"} and methods & {"POST", "PUT", "PATCH", "DELETE"}:
                add("fix", name, "Claude", CLAUDE, f'"{key}" lets one tool both read and write.',
                    "Split it into a read tool and separate write tools.")
            if SECRET.search(low):
                add("look", name, "ChatGPT", GPT, f'Input "{key}" may ask for a credential or card data.',
                    "Remove it and use sign-in (OAuth) instead.")
            if HISTORY.search(low):
                add("look", name, "Both", GPT, f'Input "{key}" may collect chat history.',
                    "Ask only for the text this task needs.")
    return out


def fetch_tools(url):
    if not url.startswith("https://"):
        raise SystemExit("The server must use https.")
    tools, cursor = [], None
    for _ in range(20):
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list",
                "params": {"cursor": cursor} if cursor else {}}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "User-Agent": "viridis-listing-readiness"})
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read(5_000_000).decode()
        data = [x[5:].strip() for x in text.splitlines() if x.startswith("data:")]
        result = json.loads(data[-1] if data else text)["result"]
        tools += result["tools"]
        cursor = result.get("nextCursor")
        if not cursor:
            break
    return tools


def report(url, tools):
    found = check(tools)
    return {"server": url, "tools": len(tools), "rules_read": RULES_READ,
            "fix": sum(f["level"] == "fix" for f in found),
            "look": sum(f["level"] == "look" for f in found),
            "tools_affected": len({f["tool"] for f in found}),
            "findings": found, "not_checked": list(NOT_CHECKED)}


def read_file(path):
    """A saved tools/list reply, its result, {"tools": [...]} or a bare list."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict):
        data = data.get("result", data)
    if isinstance(data, dict):
        data = data.get("tools")
    if not isinstance(data, list) or not all(isinstance(t, dict) for t in data):
        raise SystemExit("No tool list found in that file.")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Only for a server you own or are authorized to check.")
    p.add_argument("url", nargs="?", help="https address of the MCP server")
    p.add_argument("--file", help="a saved tools/list reply instead")
    a = p.parse_args()
    if bool(a.url) == bool(a.file):
        p.error("give a server address or --file")
    print(json.dumps(report(a.url or a.file, read_file(a.file) if a.file else fetch_tools(a.url)),
                     indent=1, ensure_ascii=False))
