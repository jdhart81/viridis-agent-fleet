"""Claim screen (``vef-claim/0.1``): would the Standing Ledger accept this cover claim?

A *claim* says that gain at one node (the source: a restored wetland, a conserved woodland)
answers for a loss at another node (the target: a cleared stand, a drained field). Offsets,
biodiversity credits and nature-positive statements all make claims of this shape.

``screen_claim(claim)`` builds a two-node Standing Ledger from the claim and runs the open
ledger itself (``simulate_ledger``, rules L1-L7) twice: once without the claimed cover, to
read what the rules would admit at the claim period, and once with it, to see whether the
ledger accepts it. It adds no ledger math. Every finding quotes the ledger rows it rests on.

SCREENING ONLY. It checks a claim against the ledger's rules for the readings and
attributes the caller gives. It does not check that any reading is true, that two sites are
ecologically equivalent beyond basin and condition class, or that any credit, offset or
contract is valid, and it is not an audit, a rating or legal advice.
"""

from __future__ import annotations

import copy
from typing import Any

from ..canonical import to_canonical_data
from ..constants import CLAIM_SCHEMA, LEDGER_SCHEMA
from .engine import simulate_ledger
from .schema import DEFAULT_RESERVE_BPS, LEDGER_NOTICE, UNITS_PER_COMPLEXITY_HA, LedgerSpecError

CLAIM_NOTICE = ("SCREENING ONLY. This checks a cover claim against the Standing Ledger rules for "
                "the readings and attributes given. It does not verify any reading, does not "
                "establish ecological equivalence beyond basin and condition class, does not "
                "rate or certify any credit, offset or contract, and is not legal advice. "
                + LEDGER_NOTICE)

_NODE_KEYS = {"id", "name", "basin", "kind", "condition_class", "site_id", "baseline_k",
              "replacement_periods", "replacement_basis", "ceiling_k_per_period", "readings"}
_CLAIM_KEYS = {"schema", "claim_id", "description", "horizon_periods", "claim_period",
               "claimed_k", "reserve_bps", "calendar", "basins", "source", "target"}


class ClaimSpecError(ValueError):
    pass


def _node(raw: Any, role: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if not isinstance(raw, dict):
        raise ClaimSpecError(f"{role}: expected an object")
    extra = sorted(set(raw) - _NODE_KEYS)
    if extra:
        raise ClaimSpecError(f"{role}: unknown key(s) {extra}")
    readings = raw.get("readings") or []
    if not isinstance(readings, list):
        raise ClaimSpecError(f"{role}.readings: expected a list")
    node = {k: v for k, v in raw.items() if k != "readings"}
    node.setdefault("kind", "ecological")
    out = []
    for index, reading in enumerate(readings):
        if not isinstance(reading, dict):
            raise ClaimSpecError(f"{role}.readings[{index}]: expected an object")
        if "node" in reading:
            raise ClaimSpecError(f"{role}.readings[{index}]: 'node' is implied by the role")
        out.append({"id": reading.get("id") or f"{role}-reading-{index}", **reading,
                    "node": node.get("id")})
    return node, out


def _ledger(claim: Any) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    if not isinstance(claim, dict):
        raise ClaimSpecError("claim: expected an object")
    if claim.get("schema") != CLAIM_SCHEMA:
        raise ClaimSpecError(f"claim.schema must be {CLAIM_SCHEMA!r}")
    extra = sorted(set(claim) - _CLAIM_KEYS)
    if extra:
        raise ClaimSpecError(f"claim: unknown key(s) {extra}")
    claim_id = claim.get("claim_id")
    if not isinstance(claim_id, str) or not claim_id.strip() or len(claim_id) > 120:
        raise ClaimSpecError("claim.claim_id: short text required")
    horizon, period = claim.get("horizon_periods"), claim.get("claim_period")
    if isinstance(period, bool) or not isinstance(period, int) or not isinstance(horizon, int) \
            or not 1 <= period <= horizon:
        raise ClaimSpecError("claim.claim_period: integer between 1 and horizon_periods")
    source, source_readings = _node(claim.get("source"), "source")
    target, target_readings = _node(claim.get("target"), "target")
    if source.get("id") == target.get("id"):
        raise ClaimSpecError("source and target must be different nodes")
    basins = claim.get("basins")
    if not isinstance(basins, list) or not basins:
        raise ClaimSpecError("claim.basins: a non-empty list")
    spec = {"schema": LEDGER_SCHEMA, "ledger_id": claim_id,
            "name": claim.get("description") or f"claim {claim_id}",
            "horizon_periods": horizon, "period_label": "period",
            "reserve_bps": claim.get("reserve_bps", DEFAULT_RESERVE_BPS),
            "basins": [{"name": b.get("id"), **b} if isinstance(b, dict) else b for b in basins],
            "nodes": [source, target]}
    if claim.get("calendar") is not None:
        spec["calendar"] = claim["calendar"]
    cover = {"id": "claimed-cover", "period": period, "from": source.get("id"),
             "to": target.get("id"), "amount_k": claim.get("claimed_k")}
    return spec, source_readings + target_readings, cover


def _row(result: dict[str, Any], period: int, node_id: str) -> dict[str, Any]:
    rows = next(p for p in result["periods"] if p["period"] == period)["nodes"]
    return next(r for r in rows if r["id"] == node_id)


def _k(units: int) -> str:
    whole, frac = divmod(units, UNITS_PER_COMPLEXITY_HA)
    return f"{whole}.{frac:06d}".rstrip("0").rstrip(".")


def screen_claim(claim: Any) -> dict[str, Any]:
    spec, readings, cover = _ledger(claim)
    try:
        before = simulate_ledger(copy.deepcopy(spec), copy.deepcopy(readings), [])
        after = simulate_ledger(copy.deepcopy(spec), copy.deepcopy(readings), [cover])
    except LedgerSpecError as exc:
        raise ClaimSpecError(str(exc)) from exc
    nodes = {n["id"]: n for n in before["nodes"]}
    basins = {b["id"]: b for b in before["basins"]}
    src_id, dst_id = cover["from"], cover["to"]
    src, dst = nodes[src_id], nodes[dst_id]
    period = cover["period"]
    s_row, d_row = _row(before, period, src_id), _row(before, period, dst_id)
    attempt = after["covers"][0]
    claimed_units = attempt["amount_units"]
    horizon_t = basins[dst["basin"]]["restoration_horizon_periods"]

    findings = [
        {"rule": "L5", "check": "economic gain never answers for ecological loss",
         "passed": not (dst["kind"] == "ecological" and src["kind"] != "ecological"),
         "evidence": f"source kind {src['kind']}, target kind {dst['kind']}"},
        {"rule": "L5", "check": "same basin", "passed": src["basin"] == dst["basin"],
         "evidence": f"source basin {src['basin']}, target basin {dst['basin']}"},
        {"rule": "L5", "check": "like for like (source class at least the target's)",
         "passed": src["condition_class"] >= dst["condition_class"],
         "evidence": f"source class {src['condition_class']}, target class {dst['condition_class']}"},
        {"rule": "L6", "check": "target can be rebuilt within the restoration horizon",
         "passed": not d_row["irreversible"],
         "evidence": f"target replacement {dst['replacement_periods']} periods, horizon {horizon_t}"},
        {"rule": "L1, L3", "check": "source has recognised gain at the claim period",
         "passed": s_row["gain_units"] > 0,
         "evidence": (f"source baseline {_k(src['baseline_units'])}, high-water "
                      f"{_k(s_row['high_water_units'])}, recognised {_k(s_row['recognised_units'])}, "
                      f"gain {_k(s_row['gain_units'])}, assignable after reserve "
                      f"{_k(s_row['assignable_units'])} complexity-ha. Zero gain means the level has "
                      "not persisted for the vesting periods (L3), or it only restores what the "
                      "node held before (L1).")},
        {"rule": "L4", "check": "target has an uncovered shortfall at the claim period",
         "passed": d_row["open_obligation_units"] > 0,
         "evidence": (f"target recognised {_k(d_row['recognised_units'])}, reading "
                      f"{_k(d_row['reading_units'])}, open obligation "
                      f"{_k(d_row['open_obligation_units'])} complexity-ha")},
    ]
    structural = all(f["passed"] for f in findings[:4])
    admissible_units = (min(s_row["assignable_units"], d_row["open_obligation_units"])
                        if structural else 0)
    findings.append({
        "rule": "L4", "check": "claimed amount within what the ledger admits",
        "passed": attempt["accepted"],
        "evidence": (f"claimed {_k(claimed_units)}, admissible {_k(admissible_units)} "
                     f"complexity-ha; ledger: "
                     f"{'accepted' if attempt['accepted'] else 'refused: ' + attempt['reason']}")})
    if attempt["accepted"]:
        verdict = "admissible"
    elif admissible_units > 0:
        verdict = "partly admissible"
    else:
        verdict = "not admissible"
    return to_canonical_data({
        "schema": CLAIM_SCHEMA,
        "claim_id": spec["ledger_id"],
        "screening_only": True,
        "verdict": verdict,
        "claimed_units": claimed_units,
        "admissible_units": admissible_units,
        "unit": before["unit"],
        "claim_period": period,
        "findings": findings,
        "ledger_without_claim": before,
        "ledger_with_claim": after,
        "notice": CLAIM_NOTICE,
    })
