# Viridis Habitat Connectivity

A free, read-only tool that measures how well patches of habitat connect, and
compares changes such as a corridor, a new woodlot or a clearing. No account or
key is needed.

Server: `https://mcp.viridisconservation.com/directory/habitat/mcp` (Streamable HTTP)

## What to have ready

- Each habitat patch: a name and its area.
- The distance between neighboring patches, edge to edge. Use 0 where they touch.

Use acres and feet, or hectares and meters.

## Try asking

- I have a 40-acre woodlot, a 25-acre woodlot and a 900-foot gap between them. How connected are they?
- Would a hedgerow or a new 10-acre woodlot connect my land better?
- Which of my habitat patches matters most for wildlife?

## Tools

| Tool | What it returns |
|---|---|
| `measure_habitat_connectivity` | Total area, connected area, the patches that matter most and the gaps most worth closing |
| `compare_habitat_options` | How much connected habitat each of up to 10 changes adds or removes |

## How it works

It uses Equivalent Connected Area, a published landscape ecology measure (Saura and
Pascual-Hortal 2007; Saura et al. 2011): the size of one unbroken patch that would be
as well connected as yours. A connection weakens with distance, as
`exp(-2 x gap / range)`. The range is how far the species travels, 1,000 meters unless
you give another. The math is fixed and no AI model is used. The code is in
[`eco-funding-agent`](../eco-funding-agent/src/viridis_eco_funding/connectivity.py).

## Limits

- It describes how habitat is laid out, not whether animals use a connection.
- It works from the numbers you give and does not look up maps or species records.
- It is not a survey, an appraisal or a permit decision. Check a plan with a local
  ecologist or forester.
- Up to 40 patches and 200 gaps a request, and 50 requests a day per caller.

Questions: justin@viridisconservation.com ·
[Privacy](https://mcp.viridisconservation.com/privacy)
