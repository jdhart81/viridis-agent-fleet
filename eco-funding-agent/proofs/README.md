# Machine-checked rules of the Standing Ledger

`StandingLedger.lean` states the ledger's accounting rules as executable Lean 4 definitions and
proves them. It uses the Lean core library only (no Mathlib), so it checks in seconds:

```bash
lean proofs/StandingLedger.lean      # checked with Lean 4.36.0
```

A clean run prints the shared test vectors and, for each headline theorem, the axioms it
rests on: `propext` and `Quot.sound`, both standard. There is no `sorry`.

| Rule | Theorems |
| --- | --- |
| L1 Ratchet; degrade-then-restore earns nothing | `step_w_mono`, `step_h_mono`, `step_ok`, `run_bounds`, `no_gain_below_baseline` |
| L2 Backed recognition | `step_backed` |
| L3 Persistence | `step_persistence` |
| L4 Double entry | `cover_conserved`, `no_overspend`, `no_overcover`, `balance_identity`, `gain_split`, `ledger_double_entry`, `clean_ledger_balances` |
| L5 Like for like, in basin | `lower_class_cannot_cover`, `other_basin_cannot_cover`, `like_for_like_forever` |
| L6 Irreversibles | `irreversible_cannot_be_covered`, `irreversible_forever` |
| L7 Gain ceiling | `step_ceiling`, `run_ceiling` |

## What this does and does not establish

Proved: the rules above hold for every possible history of readings and every possible sequence
of cover attempts, in exact integer arithmetic.

Not proved: that a reading is true; that the intelligence bound applies to ecosystems (a
conjecture); that any economy behaves as the ledger describes. The proofs are about the
bookkeeping, not about the world.

## How the proofs are tied to the code

`src/viridis_eco_funding/ledger/core.py` mirrors the Lean definitions one for one. The `#eval`
vectors in section 4 of the Lean file are the same vectors asserted in
`tests/test_invariant_8_standing_ledger.py`, and that test also checks that the proof file has no
`sorry` and still states every headline theorem. The link is by shared outputs and by review, not
by extraction: the Python is not generated from the Lean.
