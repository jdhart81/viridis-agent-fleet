# io.github.jdhart81/verdigraph

[![mcptry](https://mcptry.com/badge/io.github.jdhart81/verdigraph)](https://mcptry.com/servers/io.github.jdhart81/verdigraph)

Verifiable cognition: compile any agent file into a deterministic, content-addressed brain_id with a machine-checkable 9-invariant report. Same bytes -> same brain. Pin it, cite it, notarize it.

| | |
|---|---|
| Registry name | `io.github.jdhart81/verdigraph` |
| Endpoint (Streamable HTTP) | `https://mcp.viridisconservation.com/verdigraph/mcp` |
| Version | 0.1.1 |
| Tools | 4 |
| Source | [`verdigraph-brain-agent/`](../../verdigraph-brain-agent/) |

## Connect

No account, API key or OAuth is needed to connect, list tools or call free tools.

```json
{
  "mcpServers": {
    "viridis-verdigraph": {
      "type": "http",
      "url": "https://mcp.viridisconservation.com/verdigraph/mcp"
    }
  }
}
```

Claude Code: `claude mcp add --transport http viridis-verdigraph https://mcp.viridisconservation.com/verdigraph/mcp`

Claude, ChatGPT, VS Code, API and stdio-only clients: [docs/HOSTED_MCP.md](../HOSTED_MCP.md#connect-a-client).

## Tools

### `build_brain`

Compile an agent file into a deterministic, content-addressed brain. content = the file as a string; format = verdigraph_genome | claude_project_export | openai_assistant | prompt_list | auto. Returns brain_id, …

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `content` | string | yes | The agent file, as a string. |
| `format` | string | no | verdigraph_genome, claude_project_export, openai_assistant, prompt_list or auto (default). |
| `include_document` | boolean | no | Optional. Include the full compiled document. Default false. |
| `request_id` | string | no | Optional. Your id for this call. Repeat it to retry safely: the same request_id is never charged twice. |

### `verify_brain`

Machine-check a cognition claim: recompute the brain from the submitted content and compare against the claimed brain_id and/or content_hash. valid=true iff every claimed identifier matches the deterministic …

*read-only; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `brain_id` | string | no | Optional. The claimed brain id to check. |
| `content` | string | yes | The agent file, as a string. |
| `content_hash` | string | no | Optional. The claimed content hash to check. |
| `format` | string | no | verdigraph_genome, claude_project_export, openai_assistant, prompt_list or auto (default). |

### `detect_format`

Detect which supported agent-file format the content is (verdigraph_genome, claude_project_export, openai_assistant, prompt_list) before building.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `content` | string | yes | The agent file, as a string. |

### `describe_agent`

Return capabilities and input contract.

*read-only; structured output*

No inputs.

## Example

Request (`tools/call`, captured from the live endpoint on 2026-12-25):

```json
{
  "name": "describe_agent",
  "arguments": {}
}
```

Response (shortened):

```json
{
  "name": "verdigraph-brain-agent",
  "version": "0.1.0",
  "description": "Deterministic, content-addressed brain compilation for agent files — verifiable cognition (brain_id) with a machine-checkable invariant report.",
  "capabilities": [
    "build",
    "verify",
    "detect_format",
    "describe"
  ],
  "inputs": {
    "action": "str",
    "content": "str",
    "format": "str",
    "brain_id": "str?",
    "content_hash": "str?",
    "include_document": "bool?"
  },
  "outputs": {
    "brain_id": "str",
    "content_hash": "str",
    "invariant_report": "dict",
    "provenance": "dict"
  }
}
```

## Pricing and authentication

Read-only and verification tools are free. Paid tools include 10 free calls per caller per UTC day (up to 100 per month) over MCP; after that a call returns `payment_required` with the exact price and ways to pay, card first (credit packs or monthly auto-refill), then a monthly seat, or x402 USDC on Base. Per-call prices shown above come from the live x402 catalog; a paid tool without one states its price in that `payment_required` answer. Nothing is charged without a separate, explicit payment. A call that cannot be attempted, or that determines nothing, is not charged. Details: [docs/HOSTED_MCP.md](../HOSTED_MCP.md#what-is-free-and-what-is-paid).

## Hosted service and this repository

This server's logic, MCP adapter and tests are open source (Apache-2.0) in [`verdigraph-brain-agent/`](../../verdigraph-brain-agent/); self-hosting gives the same results for the same inputs. The hosted gateway (payments, signing keys, receipt and usage storage, rate limits) is operated by Viridis and is not in this repository. The hosted service is operated by Viridis North LLC, which also owns the "Viridis" marks. The company is owned by Justin Hart, who publishes as GitHub `jdhart81`. Contact: <justin@viridisconservation.com>.

*Generated by `scripts/server_docs.py` from the live endpoint (2026-12-25T15:24:22Z).*
