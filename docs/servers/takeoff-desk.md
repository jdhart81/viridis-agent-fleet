# io.github.jdhart81/takeoff-desk

[![mcptry](https://mcptry.com/badge/io.github.jdhart81/takeoff-desk)](https://mcptry.com/servers/io.github.jdhart81/takeoff-desk)

Draft material order for a house or fit-out, from room sizes or a plan PDF. Edit, price, export.

| | |
|---|---|
| Registry name | `io.github.jdhart81/takeoff-desk` |
| Endpoint (Streamable HTTP) | `https://mcp.viridisconservation.com/takeoff-desk/mcp` |
| Version | 0.2.0 |
| Tools | 11 |

## Connect

No account, API key or OAuth is needed to connect, list tools or call free tools.

```json
{
  "mcpServers": {
    "viridis-takeoff-desk": {
      "type": "http",
      "url": "https://mcp.viridisconservation.com/takeoff-desk/mcp"
    }
  }
}
```

Claude Code: `claude mcp add --transport http viridis-takeoff-desk https://mcp.viridisconservation.com/takeoff-desk/mcp`

Claude, ChatGPT, VS Code, API and stdio-only clients: [docs/HOSTED_MCP.md](../HOSTED_MCP.md#connect-a-client).

## Tools

### `describe_service`

What Takeoff Desk does, the packs it has, its limits and its versions. Free.

*changes records; structured output*

No inputs.

### `list_recipes`

Every material line a pack can produce: driver, factor, default waste, purchase increment, and whether the factor is geometry, a layout rule or a typical value. Packs: wood_frame_house, commercial_interior, none. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `options` | object | no | Optional. Extra settings for this call, as an object. |
| `pack` | string | no |  |

### `begin_plan_upload`

Start sending a plan-set PDF (up to 40 MB). Give its size in bytes and its SHA-256 as lowercase hex. Returns an upload_id and max_chunk_bytes. The upload is kept for one hour. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `name` | string | no |  |
| `sha256` | string | yes |  |
| `total_bytes` | integer | yes |  |

### `upload_plan_chunk`

Send the next piece of the PDF: index counts from 0, data_base64 holds at most max_chunk_bytes bytes. Pieces go in order. The reply says complete: true once every byte has arrived and the SHA-256 matches. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `data_base64` | string | yes |  |
| `index` | integer | yes |  |
| `upload_id` | string | yes |  |

### `plan_upload_status`

How much of an upload has arrived, which chunk comes next and how long it is kept. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `upload_id` | string | yes |  |

### `read_plan_set`

Read a vector plan-set PDF: pass the upload_id of a complete upload, or pdf_base64 for a file under about 700 KB. Returns the sheet list, the architect's area table, measured walls, rooms, roof outline and pitches, door …

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `name` | string | no |  |
| `pages` | array | no |  |
| `payment_ref` | string | no | Optional. A paid credit or payment reference, used only after the free daily calls. Leave it out to use the free tier or a seat. |
| `pdf_base64` | string | no |  |
| `request_id` | string | no | Optional. Your id for this call. Repeat it to retry safely: the same request_id is never charged twice. |
| `upload_id` | string | no |  |

### `estimate_house`

Material order from a model: levels, roof, openings, rooms, cabinets, options. pack picks built-in materials (wood_frame_house, commercial_interior, none). Any project can add quantities {name: value} and assemblies …

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `model` | object | yes |  |

### `revise_order`

Change an order: waste_pct_by_trade, waste_pct_by_line, buy_by_line, remove_lines, add_lines. Returns a new order with a new audit hash; net quantities never change. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `order` | object | yes |  |
| `revision` | object | yes |  |

### `price_order`

Price an order with the buyer's own unit prices (line id or material name to price per unit). Returns extended costs, totals by trade and the lines still unpriced. Materials only; no price is assumed. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `order` | object | yes |  |
| `price_book` | object | yes |  |

### `export_order`

An order as csv (spreadsheet) or text (a sheet to send a supplier). Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `format` | string | no |  |
| `order` | object | yes |  |

### `verify_order`

Check that an order still matches its audit hash. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `order` | object | yes |  |

## Pricing and authentication

Only `read_plan_set` is paid; every other tool is free. The price is stated in its `payment_required` answer before anything is charged. A plan read that is refused, fails or times out is not charged. Plan reading needs a vector PDF, and the reader has not been scored against a hand takeoff, so check the order before buying.

## Hosted service and this repository

This server is operated by Viridis; its hosted adapter is not in this repository. The hosted gateway (payments, signing keys, receipt and usage storage, rate limits) is operated by Viridis and is not in this repository. The hosted service is operated by ViridisNorth LLC; the "Viridis" marks belong to Viridis LLC; both are owned by Justin Hart, who publishes as GitHub `jdhart81`. Contact: <justin@viridisconservation.com>.

*Generated by `scripts/server_docs.py` from the live endpoint (2026-12-25T15:02:16Z).*
