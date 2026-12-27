# MCP Listing Check

Find out what could get your MCP server rejected before you submit it to the Claude directory or as a ChatGPT app.

- Checks titles, safety hints, names, descriptions and inputs against the published rules, and names the exact change.
- Matches a rejection message to the rule behind it.
- Looks for hidden instructions and risky permissions with the free Viridis Security Check server.

## Install

Claude Code: `/plugin marketplace add jdhart81/viridis-agent-fleet`, then `/plugin install mcp-listing-check@viridis-agent-fleet`

Antigravity: `agy plugin install https://github.com/jdhart81/viridis-agent-fleet/tree/main/plugins/mcp-listing-check`

No account or key. Then ask: "Is my MCP server ready to submit to Claude?"

## What leaves your machine

The listing check runs on your computer and contacts only the server you name. The security check sends the tool list you approve to `mcp.viridisconservation.com`, which does not store it. Privacy: https://mcp.viridisconservation.com/privacy

## Limits

It reads a tool list. It cannot see whether your tools work, what they return, or whether your privacy policy and demo account are ready. It does not predict approval. Viridis Security is not affiliated with Anthropic, OpenAI or Google.

Prefer a browser? https://viridis-security.com/listing-ready. A person can also review the server for a fee: details are on that page.
