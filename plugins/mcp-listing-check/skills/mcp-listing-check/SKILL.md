---
name: mcp-listing-check
description: Check an MCP server against the published listing rules for the Claude directory and ChatGPT plugins, and explain a rejection. Use when someone is about to submit an MCP server, connector or ChatGPT app, was rejected, or asks which tool annotations (readOnlyHint, destructiveHint, openWorldHint) or titles to set.
---

# Is this MCP server ready to list?

Work only on a server the person owns or is allowed to check. Never call a tool that writes, sends, deletes or pays.

1. **Get the tool list.** For a deployed server run `python3 scripts/listing_readiness.py https://their-server/mcp` from this skill's folder. It reads `tools/list` and nothing else. If the server needs sign-in or runs locally, save the `tools/list` reply as JSON and run `python3 scripts/listing_readiness.py --file tools.json`.
2. **Separate the results.** `fix` means the rule is stated and the list proves the gap. `look` depends on what the tool really does.
3. **Settle each `look` from the code.** Read the handler and pick the value that is true for the worst thing the tool can do in any mode. Give the reason in one line. If you cannot see the code, ask.
4. **Check fit first.** Some products are not accepted whatever the settings. For that, for rejection messages and for current rule links, read https://viridis-security.com/listing-ready/guide.md. If it does not load, use the source links in the results.
5. **Check the text.** Use `check_agent_manifest` on the security-check server to look for hidden instructions and risky permissions. Remove secrets first.
6. **Report** a table: tool, problem, rule link, exact change. Then list `not_checked` as open items. Offer to make the code changes, and run the check again afterwards.

Never say the server will be approved. That decision belongs to Anthropic or OpenAI, and their rules change.
