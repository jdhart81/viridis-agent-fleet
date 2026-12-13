# Changelog

## 0.4.0 (2026-12-13)

- **Rule change, L5: economic gain never covers an ecological shortfall.** Until now a cover from an economic node to an ecological one was accepted whenever basin and class allowed it, which let an economy answer for lost habitat. `coverOK` in `proofs/StandingLedger.lean` and `ledger/core.py` now refuse it; ecological gain may still answer for an economic shortfall under the other rules. New theorem `economic_cannot_cover_ecological`; `like_for_like_forever` now covers it over any history; new vector C7. Lean axioms: `propext`, `Quot.sound` only. The claim screen reports it as a finding. This narrows what was proved in the public record on 2026-12-12 (`P29.LikeForLikeCover`), which did not model node kinds; nothing proved there becomes false.
- **Draft economic readings, `vef-econ/0.1`:** `ledger/economic.py` reads a place's economy as the effective number of 2-digit NAICS sectors from US Census ZIP Business Patterns, with one suppression rule for every year. Example data and ledger for three Mad River Valley ZIP codes, 2012 to 2023; `tests/test_economic_readings.py`.
- Valuation method `vef-method/0.1.0` and every existing receipt are unchanged.

## 0.3.0 (2026-12-12)

Claim screen (schema `vef-claim/0.1`). Additive: no valuation formula, constant or default changed, so `vef-method/0.1.0` and every existing receipt are unaffected, and the ledger rules are unchanged.

- `ledger/screen.py`: `screen_claim` builds a two-node Standing Ledger from a cover claim and runs `simulate_ledger` with and without the claimed cover. It reports same basin, like for like, an irreplaceable target, persisted gain, an uncovered shortfall and over-claiming, with a verdict and the admissible amount. It adds no ledger math.
- Seventh read-only MCP tool `screen_claim`; example `examples/data/wetland_claim_SYNTHETIC.json`; `tests/test_claim_screen.py`.
- Two of the ledger's rules were sealed and proved in the public Viridis research record on 2026-12-12: `P29.StandingRatchet` (L1, L3, L7) and `P29.LikeForLikeCover` (L4, L5, L6). See github.com/jdhart81/viridis-research, `lean/ViridisStatements/P29`.

## 0.2.0 (2026-12-12)

- Live on the Viridis fleet since 2026-11-07 at `https://mcp.viridisconservation.com/eco-funding/mcp` (free rail).
- Fleet adapter: inside a fleet tree, tools are wrapped with `fleet_utils.mcp_errors.flag_error_results`, so error envelopes reach MCP clients with `isError` (fleet contract C4). Standalone this is a no-op. No change to any output or to `vef-method/0.1.0`.
- `deploy/fleet/MOUNT.md` now records the shipped layout (`eco-funding-agent/`, no x402 catalog entry).
- Registry name `io.github.jdhart81/eco-funding`, following the fleet convention (agent folder and mount name).

Standing Ledger (schema `vef-ledger/0.1`). Additive: no valuation formula, constant or default changed, so `vef-method/0.1.0` and every existing receipt are unaffected.

- `ledger/core.py`: integer rules for one node (ratchet, persistence vesting, gain ceiling) and for cover between nodes (like for like, in basin, never for an irreversible node).
- `ledger/engine.py`: `simulate_ledger`, with rules L1-L7 asserted in every period, conservative settlement on the lower end of each reading's interval, and receipt readings that are verified, site-bound, period-bound and single-use.
- `ledger/measures.py`: `distinct_complexity` (spatial redundancy discount, diagnostic), `replacement_periods_from_bound` (conjecture) and `flow_diagnostics` (Finn cycling index and Ulanowicz robustness).
- `proofs/StandingLedger.lean`: Lean 4 (core only) proofs of L1-L7 for every history and every sequence of cover attempts; checked with Lean 4.36.0; axioms `propext` and `Quot.sound` only.
- Sixth read-only MCP tool `simulate_ledger`; CLI `vef ledger`; example `examples/data/valley_ledger_SYNTHETIC.json`.
- Invariant 8 and `tests/test_invariant_8_standing_ledger.py`.

## 0.1.0 (2026-11-07)

First working version (private repository).

- Valuation core `vef-method/0.1.0`: D-Score (MEE manuscript), power-law rarefaction for T, GSIP soil index (v0.1 convention), ECA over verified habitat with HDFM links, complexity score K = D* x ECA, and an intelligence-bound complexity-capacity term (conjecture) with compute parity.
- Sealed reproducible receipts (`vef-receipt/0.1`) and offline verification; read-only VergeCommon public-record binding.
- Pool schema `vef-pool/0.1` and an integer-exact simulator for milestone and outcome-linked releases.
- MCP server with five read-only tools over stdio and Streamable HTTP; `llms.txt` and `AGENTS.md`.
- Tests for all seven invariants, D-Score golden reproduction of Run 7, docs vocabulary checks and a method-version pin.
- Hardening after an independent adversarial review:
  - Determinism: every entry point pins the decimal context, and canonical formatting no longer depends on the caller's context. Magnitudes are kept inside the double range so receipts survive plain JSON. Strings are NFC-normalized.
  - Receipts: the receipt shape is exact; there is a top-level explanation; the seal kind is checked.
  - Pools: rules reward improvement only. Receipt-backed rules need `site_id` and `calendar`, and each receipt is single-use and bound to the period of its `observed_at`.
  - Labels: the explain label is derived from content, not from a caller-supplied flag.
  - Invariant 5 and 6 scanners: an AST scan of all Python, wider patterns, and mutation self-tests. A suite-wide socket guard blocks outbound connections.
- Viridis fleet admission (AA1–AA7):
  - A gateway adapter (`adapters/mcp_server.py`, compatible with mcp 1.28.1 and 2.x) and a fleet core with `describe`, `health`, `process` and `next_steps` edges.
  - `agent.yaml` declares the agent a free rail and records its revenue model and thesis connection.
  - Registry `server.json` and `tools.json`, a mount kit and a quickstart snippet.
  - A gateway emulation check over HTTP, and `tests/test_fleet_admission.py`.
