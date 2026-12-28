# Viridis Security Check

Free, read-only security checks for people building AI agents and MCP servers. Operated by ViridisNorth LLC.

| | |
|---|---|
| Endpoint for Claude (Streamable HTTP) | `https://mcp.viridisconservation.com/security-check/mcp` |
| Endpoint for ChatGPT | `https://mcp.viridisconservation.com/chatgpt/security-check/mcp` |
| Authentication | None. No account, key or payment. |
| Tools | 3, all read-only |

## Connect

```json
{
  "mcpServers": {
    "viridis-security-check": {
      "type": "http",
      "url": "https://mcp.viridisconservation.com/security-check/mcp"
    }
  }
}
```

Claude Code: `claude mcp add --transport http viridis-security-check https://mcp.viridisconservation.com/security-check/mcp`

## What it does

Three checks on text you paste in. Nothing is fetched from your server, none of your code is run, and the text you send is not stored.

| Tool | What you give it | What you get back |
|---|---|---|
| `check_agent_manifest` | A tool manifest, `{"tools": [...]}`, with each tool's name, input schema and annotations. Optional policy (`allowed_tools`, `denied_tools`, `approval_required_tools`) and sample inputs. | A verdict (`pass`, `review` or `fail`), each check's result and severity, and how many tools were read. |
| `check_text_for_injection` | 1 to 20 text samples, 64 KiB in total. | Known prompt-injection markers found, by rule and category, with a count. |
| `check_source_snippet` | Up to 2,000 lines and 64 KiB of inline code. No repository links. | Matches against known agent and MCP weakness patterns. |

All three tools are annotated read-only, non-destructive and closed-world.

## Example prompts

1. Check this MCP tool manifest for risky permissions.
2. Does this retrieved document contain prompt-injection markers?
3. Look over this tool handler for agent security problems.

## What the results mean

Results are static indicators to review. An indicator is not a proven exploit, and a clean result does not mean a system is safe. This is not an audit or a certification.

## Limits

50 checks a day per caller and 3,000 a day across all callers, reset at 00:00 UTC. A caller is identified by a one-way hash of its network address and client, so callers that share both share one allowance. When a limit is reached the tool says so; nothing is charged.

## Data

The text you submit is checked in memory and then discarded. It is not stored, and it is not written to logs. As for all Viridis MCP services, operational logs may hold IP addresses and request metadata. Privacy policy: https://mcp.viridisconservation.com/privacy

Don't paste secrets, credentials or personal data. The checks don't need them.

## Support

justin@viridisconservation.com
