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
| `options` | object | no | Optional. Construction choices, for example {"exterior_stud": "2x4", "stud_spacing_in": 24, "roofing": "standing_seam"}. |
| `pack` | string | no | wood_frame_house, commercial_interior or none. |

### `begin_plan_upload`

Start sending a plan-set PDF (up to 40 MB). Give its size in bytes and its SHA-256 as lowercase hex. Returns an upload_id and max_chunk_bytes. The upload is kept for one hour. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `name` | string | no | Optional. A label for the plan set, for example a job name. |
| `sha256` | string | yes | SHA-256 of the PDF, as 64 lowercase hex characters. |
| `total_bytes` | integer | yes | Size of the PDF in bytes, up to 41943040 (40 MB). |

### `upload_plan_chunk`

Send the next piece of the PDF: index counts from 0, data_base64 holds at most max_chunk_bytes bytes. Pieces go in order. The reply says complete: true once every byte has arrived and the SHA-256 matches. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `data_base64` | string | yes | This piece of the PDF, base64 encoded. At most max_chunk_bytes bytes before encoding. |
| `index` | integer | yes | Position of this piece, counting from 0. Send pieces in order. |
| `upload_id` | string | yes | The upload_id that begin_plan_upload returned. |

### `plan_upload_status`

How much of an upload has arrived, which chunk comes next and how long it is kept. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `upload_id` | string | yes | The upload_id that begin_plan_upload returned. |

### `read_plan_set`

Read a vector plan-set PDF: pass the upload_id of a complete upload, or pdf_base64 for a file under about 700 KB. Returns the sheet list, the architect's area table, measured walls, rooms, roof outline and pitches, door …

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `name` | string | no | Optional. A label for the plan set, for example a job name. |
| `pages` | array | no | Optional. Sheets to read, by page number from 1. Leave out to read them all. |
| `payment_ref` | string | no | Optional. A paid credit or payment reference for this read. |
| `pdf_base64` | string | no | The whole PDF, base64 encoded, for a file under about 700 KB. |
| `request_id` | string | no | Optional. Your id for this call. Repeat it to retry safely. |
| `upload_id` | string | no | The upload_id of a finished upload. Give this or pdf_base64, not both. |

### `estimate_house`

Material order from a model: levels, roof, openings, rooms, cabinets, options. pack picks built-in materials (wood_frame_house, commercial_interior, none). Any project can add quantities {name: value} and assemblies …

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `model` | object | yes | The building. levels is a list of floors, each with floor_area_sf and, if known, wall_height_ft, exterior_wall_lf, interior_wall_lf and floor (framed, slab or none). A wall length left out is estimated and marked. Optional: name, pack, roof, openings, rooms, cabinets, options, quantities, assemblies. |

### `revise_order`

Change an order: waste_pct_by_trade, waste_pct_by_line, buy_by_line, remove_lines, add_lines. Returns a new order with a new audit hash; net quantities never change. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `order` | object | yes | The full order object from estimate_house or revise_order, unchanged. |
| `revision` | object | yes | What to change, for example {"waste_pct_by_trade": {"drywall": 12}, "remove_lines": ["line-id"], "add_lines": [{"material": "Deck screws", "unit": "box", "buy": 4}]}. |

### `price_order`

Price an order with the buyer's own unit prices (line id or material name to price per unit). Returns extended costs, totals by trade and the lines still unpriced. Materials only; no price is assumed. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `order` | object | yes | The full order object from estimate_house or revise_order, unchanged. |
| `price_book` | object | yes | Your own unit prices: line id or material name to price per unit. |

### `export_order`

An order as csv (spreadsheet) or text (a sheet to send a supplier). Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `format` | string | no | csv for a spreadsheet, or text for a sheet to send a supplier. |
| `order` | object | yes | The full order object from estimate_house or revise_order, unchanged. |

### `verify_order`

Check that an order still matches its audit hash. Free.

*changes records; structured output*

| Input | Type | Required | Description |
|---|---|---|---|
| `order` | object | yes | The full order object from estimate_house or revise_order, unchanged. |

## Example

Request (`tools/call`, captured from the live endpoint on 2026-12-25):

```json
{
  "name": "estimate_house",
  "arguments": {
    "model": {
      "levels": [
        {
          "exterior_wall_lf": 176,
          "floor": "slab",
          "floor_area_sf": 1600,
          "interior_wall_lf": 180
        }
      ],
      "name": "Ranch"
    }
  }
}
```

Response (shortened):

```json
{
  "status": "ok",
  "data": {
    "name": "Ranch",
    "recipe_version": "2026.12.24-v0.1.0",
    "pack": "wood_frame_house",
    "model": {
      "name": "Ranch",
      "levels": [
        {
          "floor_area_sf": 1600,
          "exterior_wall_lf": 176,
          "interior_wall_lf": 180,
          "floor": "slab"
        }
      ]
    },
    "options": {
      "average_joist_span_ft": "14",
      "average_opening_width_ft": "3",
      "drywall_screw_in": "16",
      "exterior_stud": "2x6",
      "interior_stud": "2x4",
      "interior_wall_lf_per_floor_sf": "0.10",
      "joist": "2x10",
      "joist_spacing_in": "16",
      "paint_coats": "2",
      "plan_aspect_ratio": "1.6",
      "rafter": "2x10",
      "rafter_spacing_in": "24",
      "roofing": "shingles",
      "sheathing_edge_nail_in": "6",
      "sheathing_field_nail_in": "12",
      "slab_thickness_in": "4",
      "stud_spacing_in": "16"
    },
    "drivers": {
      "base_lf": "536",
      "bathing_rooms": "0",
      "bathrooms": "0",
  …
```

## Pricing and authentication

Only `read_plan_set` is paid; every other tool is free. The price is stated in its `payment_required` answer before anything is charged. A plan read that is refused, fails or times out is not charged. Plan reading needs a vector PDF, and the reader has not been scored against a hand takeoff, so check the order before buying.

## Hosted service and this repository

This server is operated by Viridis; its hosted adapter is not in this repository. The hosted gateway (payments, signing keys, receipt and usage storage, rate limits) is operated by Viridis and is not in this repository. The hosted service is operated by Viridis North LLC, which also owns the "Viridis" marks. The company is owned by Justin Hart, who publishes as GitHub `jdhart81`. Contact: <justin@viridisconservation.com>.

*Generated by `scripts/server_docs.py` from the live endpoint (2026-12-25T15:24:22Z).*
