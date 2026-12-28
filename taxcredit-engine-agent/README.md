# Viridis Tax Credit Engine

Deterministic scenario calculations for US clean-energy credits 45Q, 45V,
45Y, 48E, and an enumerated MVP set of 45X components. The serving path is
stdlib arithmetic plus a bundled, versioned rule pack: no inference, paid API,
or network dependency.

Every calculation returns:

- `eligible`, `ineligible`, or `indeterminate` (missing facts fail closed);
- an exact-decimal amount, rate/tier, eligibility flags, and formula steps;
- official-source metadata and the rule-pack SHA-256;
- `audit_sha256` plus a ready-to-use notary payload.

This is a scenario estimator, not tax, legal, filing, lifecycle-analysis, or
investment advice. 45V requires a caller-supplied, externally verified
45VH2-GREET intensity and evidence digest; the engine does not run GREET.

## Rules as of 2026-12-24 (0.2.0)

- 45Y uses the 2026 amounts the IRS published in Notice 2026-47.
- 45Q asks whether the taxpayer is a specified foreign or foreign-influenced entity
  (no credit for tax years beginning after 2025-07-04, Notice 2026-50).
- 48E takes tax years 2025 to 2033 and applies the flat 30% rate to fuel cells that
  begin construction after 2025. It says when the tax year given is not the
  year the property goes into service.
- `get_rule_pack` lists every fact a credit needs and what it means.

Not modeled: 45Y energy community and domestic content increases, 45Q legacy
equipment (in service before 2023), and 45Q, 45V and 45Y amounts for 2027, which
the IRS has not published.

## MCP

```bash
python3 adapters/mcp_server.py
python3 adapters/mcp_server.py --serve
```

Tools: `calculate_tax_credit`, `list_rule_packs`, `get_rule_pack`,
`verify_tax_credit_result`, and `describe_agent`.

Hosted route: `https://mcp.viridisconservation.com/taxcredit-engine/mcp`.
Pricing: 10 free calls per UTC day (up to 100 per month), then $2.00 per calculation through the
fleet payment-credit gate. Rule-pack reads and verification are always free.

## Test

```bash
python3 -m unittest discover -s tests -v
```


## Worked example (copy-paste)

One `tools/call` against the live endpoint — no auth, no signup; the first
10 state-changing calls per day are free, then $2.00/call
(Stripe Checkout for humans, or an a2a escrow via `payment_ref` for agents —
the 402 envelope carries both sets of instructions).

```bash
curl -s https://mcp.viridisconservation.com/taxcredit-engine/mcp \
  -H 'content-type: application/json' \
  -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "calculate_tax_credit", "arguments": {"credit": "45V", "facts": {"tax_year": 2026, "tax_year_begin_date": "2026-01-01", "kg_hydrogen": "1000", "lifecycle_kg_co2e_per_kg_h2": "0.44", "greet_version": "45VH2-GREET-2025", "evidence_digest": "f250287337c30f55ccc5dd3ed85253c3a2ea7b300e97877aece1c726941cdad0", "pwa_met": true, "produced_in_us": true, "construction_begin_date": "2026-01-01", "placed_in_service_date": "2026-01-01", "section_45q_claimed_for_facility": false, "tax_exempt_bond_financing_percent": "0"}}}}'
```

Real response (from this exact request; long fields truncated):

```json
{
  "status": "ok",
  "data": {
    "credit": "45V",
    "tax_year": 2026,
    "calculation_status": "eligible",
    "credit_amount_usd": "3280.00",
    "rate": {
      "amount_usd": "3.28",
      "per": "kg_hydrogen",
      "pwa_multiplier_applied": true,
      "tax_exempt_bond_reduction_percent": "0"
    },
    "tier": "tier_4",
    "eligibility_flags": [
      {
        "id": "45V-US",
        "status": "pass",
        "detail": "hydrogen produced in US"
      },
      {
        "id": "45V-CONSTRUCTION",
        "status": "pass",
        "detail": "construction begins before 2028"
      },
      "... 4 more"
    ],
    "assumptions": [
      "Lifecycle intensity is accepted from the supplied external GREET evidence; this service does not run GREET."
    ],
    "audit_trail": [
      {
        "rule_id": "45V-TIER-RATE",
        "formula": "kg H2 \u00d7 tier rate",
        "operands": {
          "kg_hydrogen": "1000",
          "lifecycle_intensity": "0.44",
          "rate_usd": "3.28",
          "bond_reduction_factor": "1"
        },
        "result_usd": "3280.00"
      }
    ],
    "rule_pack": {
      "version": "2026.12.24-v0.2.0",
      "effective_as_of": "2026-12-24",
      "sha256": "c2584c0e9f46c3b59e01d35062247b29cb090261fb911ed1683e148bd64b2258",
      "sources": [
        {
          "id": "irc-45v",
          "authority": "Internal Revenue Code section 45V",
          "title": "Clean hydrogen production credit",
          "publisher": "United States Congress / Internal Revenue Service",
          "url": "https://www.irs.gov/instructions/i7210",
          "accessed_on": "2026-07-12"
        },
        {
          "id": "45vh2-greet",
          "authority": "45VH2-GREET lifecycle analysis framework",
          "title": "Lifecycle greenhouse-gas emissions evidence for section 45V",
          "publisher": "United States Department of Energy",
          "url": "https://www.energy.gov/cmei/greet",
          "accessed_on": "2026-07-12"
        },
        "... 2 more"
      ]
    },
    "input_sha256": "99c4a5b5566c43f76d10db444ffd5a5b77b95f90f1d275e328bf7b915e70d0be",
    "disclaimer": "Deterministic scenario estimate only. Not filing, legal, tax, accounting, engineering, lifecycle-analysis, or investment advice. Confirm facts, elections, recap ...",
    "audit_sha256": "b938af44859424f9be295f9dd819715b1a648aa1dd63f88322aaecb80ef532ef",
    "notary_payload": {
      "content_digest": "b938af44859424f9be295f9dd819715b1a648aa1dd63f88322aaecb80ef532ef",
      "context": "taxcredit-engine:45V:2026",
      "digest_algorithm": "sha256"
    }
  }
}
```
