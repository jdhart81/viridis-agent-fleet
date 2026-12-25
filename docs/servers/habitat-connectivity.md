# io.github.jdhart81/habitat-connectivity

[![mcptry](https://mcptry.com/badge/io.github.jdhart81/habitat-connectivity)](https://mcptry.com/servers/io.github.jdhart81/habitat-connectivity)

How connected are your woods? Measure habitat patches and see where a corridor helps most. Free.

| | |
|---|---|
| Registry name | `io.github.jdhart81/habitat-connectivity` |
| Endpoint (Streamable HTTP) | `https://mcp.viridisconservation.com/habitat/mcp` |
| Version | 1.0.0 |
| Tools | 2 |

## Connect

No account, API key or OAuth is needed to connect, list tools or call free tools.

```json
{
  "mcpServers": {
    "viridis-habitat-connectivity": {
      "type": "http",
      "url": "https://mcp.viridisconservation.com/habitat/mcp"
    }
  }
}
```

Claude Code: `claude mcp add --transport http viridis-habitat-connectivity https://mcp.viridisconservation.com/habitat/mcp`

Claude, ChatGPT, VS Code, API and stdio-only clients: [docs/HOSTED_MCP.md](../HOSTED_MCP.md#connect-a-client).

## Tools

### `measure_habitat_connectivity`

Measure how well connected patches of habitat are, from their areas and the distances between them. Use this when someone asks how fragmented their land is, which patch matters most, or where a wildlife corridor would …

*read-only; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `gaps` | array | no | Distances between patches: from, to (patch names) and distance, edge to edge. 0 means they touch or a corridor joins them. A pair left out counts as not directly connected. |
| `movement_range_m` | number | no | How far the species of interest travels between patches, in meters. Default 1000. |
| `patches` | array of object | yes | Habitat patches, 1 to 40. Each has a name and an area, and may have quality from 0 to 1 (1 is excellent, the default). |
| `units` | string | no | 'metric' for hectares and meters (default) or 'us' for acres and feet. |

### `compare_habitat_options`

Compare changes to a piece of land by how much connected habitat each one adds or removes. Use this when someone is weighing a hedgerow or corridor, planting a new woodlot, or clearing a patch. Give today's patches and …

*read-only; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `gaps` | array | no | Distances between patches: from, to (patch names) and distance, edge to edge. 0 means they touch or a corridor joins them. A pair left out counts as not directly connected. |
| `movement_range_m` | number | no | How far the species of interest travels between patches, in meters. Default 1000. |
| `options` | array of object | yes | 1 to 10 changes to compare. Each has a name and one or more of add_patches (like patches), remove_patches (names) and set_gaps (like gaps; replaces a distance or adds one). |
| `patches` | array of object | yes | Habitat patches, 1 to 40. Each has a name and an area, and may have quality from 0 to 1 (1 is excellent, the default). |
| `units` | string | no | 'metric' for hectares and meters (default) or 'us' for acres and feet. |

## Example

Request (`tools/call`, captured from the live endpoint on 2026-12-25):

```json
{
  "name": "measure_habitat_connectivity",
  "arguments": {
    "gaps": [
      {
        "distance": 0,
        "from": "north woods",
        "to": "creek strip"
      },
      {
        "distance": 900,
        "from": "creek strip",
        "to": "south woods"
      }
    ],
    "patches": [
      {
        "area": 40,
        "name": "north woods"
      },
      {
        "area": 25,
        "name": "south woods"
      },
      {
        "area": 5,
        "name": "creek strip"
      }
    ],
    "units": "us"
  }
}
```

Response (shortened):

```json
{
  "status": "ok",
  "summary": "70 acres of habitat works like one unbroken patch of 62.85 acres (89.8%).",
  "total_area": 70.0,
  "connected_area": 62.85,
  "connected_percent": 89.8,
  "area_unit": "acres",
  "gaps": [
    {
      "from": "creek strip",
      "to": "north woods",
      "distance": 0.0,
      "connection_strength": 1.0
    },
    {
      "from": "creek strip",
      "to": "south woods",
      "distance": 900.0,
      "connection_strength": 0.578
    }
  ],
  "most_important_patches": [
    {
      "name": "north woods",
      "connected_area_lost_without_it": 34.66
    },
    {
      "name": "south woods",
      "connected_area_lost_without_it": 17.85
    },
    {
      "name": "creek strip",
      "connected_area_lost_without_it": 15.68
    }
  ],
  "best_gaps_to_close": [
    {
      "from": "creek strip",
      "to": "south woods",
      "connected_area_gained": 7.15
  …
```

## Pricing and authentication

Both tools are free, up to a daily limit. There is no paid tool here.

## Hosted service and this repository

This server is operated by Viridis; its hosted adapter is not in this repository. The hosted gateway (payments, signing keys, receipt and usage storage, rate limits) is operated by Viridis and is not in this repository. The hosted service is operated by Viridis North LLC, which also owns the "Viridis" marks. The company is owned by Justin Hart, who publishes as GitHub `jdhart81`. Contact: <justin@viridisconservation.com>.

*Generated by `scripts/server_docs.py` from the live endpoint (2026-12-25T15:24:22Z).*
