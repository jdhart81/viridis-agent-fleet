"""Standing Ledger simulator (``vef-ledger/0.1``). ACCOUNTING SIMULATION ONLY.

The ledger keeps standing complexity on the books and recognises only net gain that
holds itself. It balances, period by period and basin by basin:

    shortfall = applied cover + open obligation

Rules (each is a runtime assertion here, a test in
``tests/test_invariant_8_standing_ledger.py`` and a theorem in
``proofs/StandingLedger.lean``):

* **L1 Ratchet.** A node's high-water mark and recognised level never fall. Standing
  complexity at baseline is recognised and has no gain attached, so drawing a node down
  and restoring it earns nothing.
* **L2 Backed recognition.** A newly recognised level is never above what stands now.
* **L3 Persistence.** A level is recognised only after it has been observed for
  ``vesting_periods`` consecutive periods. A period without a reading recognises nothing.
* **L4 Double entry.** For every node, shortfall = applied cover + open obligation and
  recognised gain = reserve + assigned + assignable. Across the ledger, total gain assigned
  equals total cover applied.
* **L5 Like for like, in basin.** Gain can cover a shortfall only in the same basin and
  only from a node of the same or a higher condition class.
* **L6 Irreversibles.** A node whose replacement time exceeds its basin's restoration
  horizon can never be covered: only its own regrowth meets the obligation.
* **L7 Gain ceiling.** With a ceiling, the high-water mark rises by at most the ceiling
  per period; a reading above it is clipped and flagged.

Readings settle on the lower end of their interval (``k_low``, or the receipt's 95 %
lower bound), so gain is counted conservatively.
"""

from __future__ import annotations

from typing import Any

from .._decimal import pinned, quantize_input
from ..canonical import to_canonical_data
from ..constants import CONJECTURE_LABEL
from ..pool.simulator import _calendar_period
from ..receipt import verify_receipt
from . import core
from .schema import (
    LEDGER_NOTICE,
    UNITS_PER_COMPLEXITY_HA,
    LedgerSpecError,
    normalize_ledger,
    to_units,
)


def _number(value: Any, field: str) -> int:
    try:
        return to_units(quantize_input(value, field=field), field)
    except LedgerSpecError:
        raise
    except ValueError as exc:
        raise LedgerSpecError(str(exc)) from exc


def _period(value: Any, field: str, horizon: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= horizon:
        raise LedgerSpecError(f"{field}: integer between 1 and horizon_periods "
                              "(period 0 is the baseline)")
    return value


def _readings(ledger: dict[str, Any], nodes: dict[str, dict[str, Any]],
              readings: Any) -> tuple[dict[tuple[int, str], dict[str, Any]], list[dict[str, Any]]]:
    if readings is None:
        readings = []
    if not isinstance(readings, list):
        raise LedgerSpecError("readings: expected a list")
    by_key: dict[tuple[int, str], dict[str, Any]] = {}
    log: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_seals: set[str] = set()
    for index, raw in enumerate(readings):
        field = f"readings[{index}]"
        if not isinstance(raw, dict):
            raise LedgerSpecError(f"{field}: expected an object")
        extra = sorted(set(raw) - {"id", "period", "node", "k", "k_low", "receipt", "basis", "note"})
        if extra:
            raise LedgerSpecError(f"{field}: unknown key(s) {extra}")
        reading_id = raw.get("id") or f"reading-{index}"
        if not isinstance(reading_id, str) or reading_id in seen_ids:
            raise LedgerSpecError(f"{field}.id: missing or duplicate reading id")
        seen_ids.add(reading_id)
        period = _period(raw.get("period"), f"{field}.period", ledger["horizon_periods"])
        node_id = raw.get("node")
        if node_id not in nodes:
            raise LedgerSpecError(f"{field}.node: unknown node {node_id!r}")
        node = nodes[node_id]
        has_receipt, has_k = raw.get("receipt") is not None, raw.get("k") is not None
        if has_receipt == has_k:
            raise LedgerSpecError(f"{field}: give exactly one of 'receipt' or 'k'")
        if has_receipt:
            if raw.get("k_low") is not None:
                raise LedgerSpecError(f"{field}: k_low cannot accompany a receipt")
            report = verify_receipt(raw["receipt"])
            reason = ""
            if not report["valid"]:
                reason = "receipt failed verification"
            elif node["site_id"] is None or ledger["calendar"] is None:
                reason = "receipt readings need the node's site_id and the ledger calendar"
            else:
                receipt = to_canonical_data(raw["receipt"])
                seal = receipt["seal"]["digest"]
                receipt_period = _calendar_period(ledger["calendar"],
                                                  receipt["result"]["observed_at"])
                if receipt["result"]["site_id"] != node["site_id"]:
                    reason = "receipt is for a different site"
                elif seal in seen_seals:
                    reason = "receipt already used in this ledger"
                elif receipt_period is None:
                    reason = ("receipt has no usable observed_at date on or after the ledger "
                              "calendar start")
                elif receipt_period != period:
                    reason = (f"receipt observed_at falls in period {receipt_period}, "
                              f"not period {period}")
            if reason:
                log.append({"id": reading_id, "period": period, "node": node_id,
                            "basis": "receipt", "accepted": False, "reason": reason})
                continue
            seen_seals.add(seal)
            quantity = receipt["result"]["quantities"]["complexity_score"]
            units = to_units(quantity["uncertainty"]["ci95"][0], f"{field}.receipt")
            basis = "receipt"
        else:
            basis = raw.get("basis", "hypothetical")
            if basis != "hypothetical":
                raise LedgerSpecError(f"{field}.basis: a reading without a receipt is "
                                      "'hypothetical'")
            units = _number(raw["k"], f"{field}.k")
            if raw.get("k_low") is not None:
                low = _number(raw["k_low"], f"{field}.k_low")
                if low > units:
                    raise LedgerSpecError(f"{field}.k_low: must not exceed k")
                units = low
        key = (period, node_id)
        if key in by_key:
            raise LedgerSpecError(f"{field}: node {node_id!r} already has a reading in "
                                  f"period {period}")
        by_key[key] = {"units": units, "basis": basis, "reading_id": reading_id}
        log.append({"id": reading_id, "period": period, "node": node_id, "basis": basis,
                    "accepted": True, "reason": "", "settled_units": units})
    return by_key, log


def _covers(ledger: dict[str, Any], nodes: dict[str, dict[str, Any]],
            covers: Any) -> dict[int, list[dict[str, Any]]]:
    if covers is None:
        covers = []
    if not isinstance(covers, list):
        raise LedgerSpecError("covers: expected a list")
    by_period: dict[int, list[dict[str, Any]]] = {}
    seen_ids: set[str] = set()
    for index, raw in enumerate(covers):
        field = f"covers[{index}]"
        if not isinstance(raw, dict):
            raise LedgerSpecError(f"{field}: expected an object")
        extra = sorted(set(raw) - {"id", "period", "from", "to", "amount_k", "note"})
        if extra:
            raise LedgerSpecError(f"{field}: unknown key(s) {extra}")
        cover_id = raw.get("id") or f"cover-{index}"
        if not isinstance(cover_id, str) or cover_id in seen_ids:
            raise LedgerSpecError(f"{field}.id: missing or duplicate cover id")
        seen_ids.add(cover_id)
        period = _period(raw.get("period"), f"{field}.period", ledger["horizon_periods"])
        for end in ("from", "to"):
            if raw.get(end) not in nodes:
                raise LedgerSpecError(f"{field}.{end}: unknown node {raw.get(end)!r}")
        amount = _number(raw.get("amount_k"), f"{field}.amount_k")
        if amount <= 0:
            raise LedgerSpecError(f"{field}.amount_k: must be at least one micro complexity-hectare")
        by_period.setdefault(period, []).append(
            {"id": cover_id, "period": period, "from": raw["from"], "to": raw["to"],
             "amount_units": amount})
    return by_period


def _node_row(spec: dict[str, Any], acct: dict[str, Any], reserve_bps: int, horizon: int,
              reading: dict[str, Any] | None, clipped: bool) -> dict[str, Any]:
    short = core.shortfall(acct)
    return {
        "id": spec["id"],
        "reading_units": acct["node"]["x"],
        "reading_basis": reading["basis"] if reading is not None else "none",
        "high_water_units": acct["node"]["h"],
        "recognised_units": acct["node"]["w"],
        "gain_units": core.gain(acct),
        "reserve_units": core.reserve(reserve_bps, acct),
        "assigned_units": acct["out"],
        "assignable_units": core.assignable(reserve_bps, acct),
        "shortfall_units": short,
        "cover_applied_units": min(acct["cover"], short),
        "open_obligation_units": core.open_obligation(acct),
        "irreversible": acct["repl"] > horizon,
        "clipped_at_ceiling": clipped,
    }


@pinned
def simulate_ledger(ledger_spec: Any, readings: Any = None, covers: Any = None) -> dict[str, Any]:
    ledger = normalize_ledger(ledger_spec)
    nodes = {node["id"]: node for node in ledger["nodes"]}
    basins = {basin["id"]: basin for basin in ledger["basins"]}
    basin_index = {basin_id: index for index, basin_id in enumerate(sorted(basins))}
    reading_map, reading_log = _readings(ledger, nodes, readings)
    cover_map = _covers(ledger, nodes, covers)
    reserve_bps = ledger["reserve_bps"]

    accounts: dict[str, dict[str, Any]] = {
        node_id: {"node": core.init_node(spec["baseline_units"]), "base": spec["baseline_units"],
                  "cls": spec["condition_class"], "basin": basin_index[spec["basin"]],
                  "kind": 0 if spec["kind"] == "ecological" else 1,
                  "repl": spec["replacement_periods"], "cover": 0, "out": 0}
        for node_id, spec in nodes.items()}
    checks = {"ratchet": True, "backed_recognition": True, "persistence": True,
              "double_entry": True, "like_for_like_in_basin": True,
              "irreversibles_never_covered": True, "gain_ceiling": True}
    cover_log: list[dict[str, Any]] = []
    periods: list[dict[str, Any]] = []

    def close(period: int, used: dict[str, dict[str, Any]], clipped: set[str],
              events: list[dict[str, Any]]) -> None:
        rows = [_node_row(nodes[node_id], accounts[node_id], reserve_bps,
                          basins[nodes[node_id]["basin"]]["restoration_horizon_periods"],
                          used.get(node_id), node_id in clipped)
                for node_id in sorted(nodes)]
        for row in rows:
            if row["shortfall_units"] != row["cover_applied_units"] + row["open_obligation_units"] \
                    or row["gain_units"] != (row["reserve_units"] + row["assigned_units"]
                                             + row["assignable_units"]):
                checks["double_entry"] = False
                raise AssertionError("Standing Ledger L4: node identity violated")
            if row["irreversible"] and accounts[row["id"]]["cover"] != 0:
                checks["irreversibles_never_covered"] = False
                raise AssertionError("Standing Ledger L6: irreversible node was covered")
        if sum(a["out"] for a in accounts.values()) != sum(a["cover"] for a in accounts.values()):
            checks["double_entry"] = False
            raise AssertionError("Standing Ledger L4: assigned gain differs from cover")
        basin_rows = []
        for basin_id in sorted(basins):
            members = [row for row in rows if nodes[row["id"]]["basin"] == basin_id]
            total = {key: sum(row[key] for row in members) for key in (
                "reading_units", "high_water_units", "recognised_units", "gain_units",
                "reserve_units", "assigned_units", "assignable_units", "shortfall_units",
                "cover_applied_units", "open_obligation_units")}
            basin_rows.append({
                "id": basin_id,
                "standing_units": total["reading_units"],
                **{key: value for key, value in total.items() if key != "reading_units"},
                "irreversible_open_units": sum(row["open_obligation_units"] for row in members
                                               if row["irreversible"]),
                "balanced": total["open_obligation_units"] == 0,
            })
        periods.append({"period": period, "basins": basin_rows, "nodes": rows, "covers": events,
                        "balanced": all(row["balanced"] for row in basin_rows)})

    close(0, {}, set(), [])
    for period in range(1, ledger["horizon_periods"] + 1):
        used: dict[str, dict[str, Any]] = {}
        clipped: set[str] = set()
        for node_id in sorted(nodes):
            spec = nodes[node_id]
            acct = accounts[node_id]
            before = acct["node"]
            reading = reading_map.get((period, node_id))
            cap = spec["max_gain_per_period_units"]
            vesting = basins[spec["basin"]]["vesting_periods"]
            value = reading["units"] if reading is not None else None
            after = core.step(vesting, cap, before, value)
            if reading is not None:
                used[node_id] = reading
                if cap is not None and value > before["h"] + cap:
                    clipped.add(node_id)
            # L1, L2, L3, L7: hard guards (theorems step_w_mono, step_h_mono, step_backed,
            # step_persistence, step_ceiling)
            if after["w"] < before["w"] or after["h"] < before["h"] or after["w"] > after["h"]:
                checks["ratchet"] = False
                raise AssertionError("Standing Ledger L1: ratchet violated")
            if after["w"] > max(before["w"], after["x"]):
                checks["backed_recognition"] = False
                raise AssertionError("Standing Ledger L2: recognition not backed")
            if after["w"] > before["w"] and not (len(after["win"]) == vesting + 1
                                                 and min(after["win"]) >= after["w"]):
                checks["persistence"] = False
                raise AssertionError("Standing Ledger L3: recognition without persistence")
            if cap is not None and after["h"] > before["h"] + cap:
                checks["gain_ceiling"] = False
                raise AssertionError("Standing Ledger L7: gain ceiling exceeded")
            accounts[node_id] = {**acct, "node": after}

        events: list[dict[str, Any]] = []
        for attempt in cover_map.get(period, []):
            source, target = attempt["from"], attempt["to"]
            if source == target:
                reason = "source and target are the same node"
            else:
                horizon = basins[nodes[target]["basin"]]["restoration_horizon_periods"]
                new_source, new_target, reason = core.apply_cover(
                    horizon, reserve_bps, accounts[source], accounts[target],
                    attempt["amount_units"])
                if not reason:
                    if nodes[source]["basin"] != nodes[target]["basin"] or \
                            (nodes[target]["kind"] == "ecological"
                             and nodes[source]["kind"] != "ecological") or \
                            nodes[source]["condition_class"] < nodes[target]["condition_class"]:
                        checks["like_for_like_in_basin"] = False
                        raise AssertionError("Standing Ledger L5: cover is not like for like")
                    accounts[source], accounts[target] = new_source, new_target
            event = {**attempt, "accepted": not reason, "reason": reason}
            events.append(event)
            cover_log.append(event)
        close(period, used, clipped, events)

    last = periods[-1]
    uses_bound = any(spec["replacement_basis"] == "intelligence_bound"
                     or spec["gain_ceiling_basis"] == "intelligence_bound"
                     for spec in nodes.values())
    gain_total = sum(row["gain_units"] for row in last["nodes"])
    open_total = sum(row["open_obligation_units"] for row in last["nodes"])
    unbalanced = [row["id"] for row in last["basins"] if not row["balanced"]]
    explanation = (
        f"ACCOUNTING SIMULATION ONLY. Ledger {ledger['ledger_id']}: {len(nodes)} node(s) in "
        f"{len(basins)} basin(s) over {ledger['horizon_periods']} {ledger['period_label']}(s). "
        f"Recognised net complexity gain is {gain_total} micro complexity-hectares; open "
        f"obligation is {open_total}. "
        + ("Every basin balances: no node stands below its recognised level without cover. "
           if not unbalanced else
           f"Basin(s) {', '.join(unbalanced)} do not balance: standing complexity is below the "
           "recognised level and the shortfall is not covered. ")
        + "Standing complexity is never assigned; only gain that has persisted is recognised, and "
          "gain covers a shortfall only in the same basin, from the same or a higher condition "
          "class, and never for an irreversible node. ")
    if uses_bound:
        explanation += ("At least one replacement time or gain ceiling is derived from the "
                        "intelligence bound, which is a conjecture; do not rely on it without "
                        "independent review. ")
    explanation += LEDGER_NOTICE
    return to_canonical_data({
        "schema": ledger["schema"],
        "ledger_id": ledger["ledger_id"],
        "simulation_only": True,
        "unit": {"name": "micro complexity-hectare",
                 "per_complexity_hectare": UNITS_PER_COMPLEXITY_HA},
        "period_label": ledger["period_label"],
        "reserve_bps": reserve_bps,
        "calendar": ledger["calendar"],
        "basins": ledger["basins"],
        "nodes": ledger["nodes"],
        "periods": periods,
        "final": {"basins": last["basins"], "nodes": last["nodes"], "balanced": last["balanced"]},
        "readings": reading_log,
        "covers": cover_log,
        "invariants": checks,
        "uses_intelligence_bound": uses_bound,
        "labels": {"intelligence_bound": CONJECTURE_LABEL if uses_bound else "not used"},
        "explanation": explanation,
        "notice": LEDGER_NOTICE,
    })
