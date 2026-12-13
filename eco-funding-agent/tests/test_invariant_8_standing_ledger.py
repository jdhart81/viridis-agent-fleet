"""Invariant 8 - Standing Ledger: standing complexity stays on the books; only net gain
that holds itself is recognised; shortfalls balance against cover like for like.

Sub-rules L1-L7 (see docs/INVARIANTS.md). Three layers:

1. the integer core (``ledger/core.py``) reproduces the output vectors evaluated by the
   machine-checked Lean model in ``proofs/StandingLedger.lean``;
2. seeded random histories check each rule against an independent closed form;
3. the simulator (``simulate_ledger``) holds every rule on random ledgers with random
   cover attempts, and its documents, labels and vocabulary follow the repository limits.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from decimal import Decimal

import pytest
from conftest import DATA, ROOT, clone, load_json

from viridis_eco_funding import (
    LEDGER_NOTICE,
    LedgerSpecError,
    distinct_complexity,
    flow_diagnostics,
    make_receipt,
    replacement_periods_from_bound,
    simulate_ledger,
)
from viridis_eco_funding.canonical import canonical_dumps, to_plain_json
from viridis_eco_funding.ledger import core

PROOF = ROOT / "proofs" / "StandingLedger.lean"

# --- 1. Vectors shared with the Lean model (proofs/StandingLedger.lean, section 4) ----------

NODE_VECTORS = [  # (V, cap, baseline, readings, (h, w, x))
    (2, None, 100, [110, 120, 130, 130, 130], (130, 130, 130)),
    (1, None, 100, [40, 70, 100, 100, 100], (100, 100, 100)),
    (2, None, 100, [150, 100, 100, 100], (150, 100, 100)),
    (1, 10, 100, [500, 500, 500], (130, 120, 130)),
    (1, None, 100, [120, None, None, 120, 120], (120, 120, 120)),
    (1, None, 100, [120, 120, 90], (120, 120, 90)),
    (2, None, 100, [120, 115, 125, 125, 125], (125, 125, 125)),
]


def acct(w, x, base, cls, basin, repl, kind=0):
    return {"node": {"h": w, "w": w, "win": [x], "x": x}, "base": base, "cls": cls,
            "basin": basin, "kind": kind, "repl": repl, "cover": 0, "out": 0}


COVER_VECTORS = [  # (source, target, amount, (source.out, target.cover)); H = 50, reserve 1000 bps
    (acct(200, 200, 100, 3, 1, 10), acct(100, 60, 100, 3, 1, 10), 40, (40, 40)),
    (acct(200, 200, 100, 2, 1, 10), acct(100, 60, 100, 5, 1, 10), 40, (0, 0)),
    (acct(200, 200, 100, 5, 2, 10), acct(100, 60, 100, 5, 1, 10), 40, (0, 0)),
    (acct(200, 200, 100, 5, 1, 10), acct(100, 60, 100, 5, 1, 300), 40, (0, 0)),
    (acct(200, 200, 100, 5, 1, 10), acct(300, 100, 100, 3, 1, 10), 91, (0, 0)),
    (acct(200, 200, 100, 5, 1, 10), acct(100, 60, 100, 3, 1, 10), 41, (0, 0)),
    (acct(200, 200, 100, 5, 1, 10, kind=1), acct(100, 60, 100, 3, 1, 10), 40, (0, 0)),  # C7
]


@pytest.mark.parametrize("vesting,cap,baseline,readings,expected", NODE_VECTORS)
def test_core_matches_lean_node_vectors(vesting, cap, baseline, readings, expected):
    node = core.run(vesting, cap, baseline, readings)
    assert (node["h"], node["w"], node["x"]) == expected


@pytest.mark.parametrize("source,target,amount,expected", COVER_VECTORS)
def test_core_matches_lean_cover_vectors(source, target, amount, expected):
    new_source, new_target, reason = core.apply_cover(50, 1000, source, target, amount)
    assert (new_source["out"], new_target["cover"]) == expected
    assert bool(reason) == (expected == (0, 0))


def test_proof_file_is_complete_and_carries_the_same_vectors():
    text = PROOF.read_text(encoding="utf-8")
    assert not re.search(r"\b(sorry|admit)\b", text)
    assert not re.search(r"(?m)^\s*axiom\b", text)
    for name in ("no_gain_below_baseline", "step_persistence", "run_ceiling",
                 "irreversible_forever", "like_for_like_forever", "ledger_double_entry",
                 "clean_ledger_balances", "no_overspend", "no_overcover", "gain_split",
                 "economic_cannot_cover_ecological"):
        assert f"theorem {name}" in text, name
        assert f"#print axioms {name}" in text, name
    for vesting, cap, baseline, readings, _ in NODE_VECTORS:
        cap_text = "none" if cap is None else f"(some {cap})"
        seq = ", ".join("none" if r is None else f"some {r}" for r in readings)
        assert f"#eval view (run {vesting} {cap_text} {baseline} [{seq}])" in text


# --- 2. Each rule against an independent closed form, on random histories -------------------

def reference_recognised(vesting, baseline, effective):
    """w_t = max(b, max over full windows of the window minimum): written from the rule's
    statement, not from the step function."""
    series = [baseline] + effective
    best = baseline
    for end in range(vesting, len(series)):
        best = max(best, min(series[end - vesting:end + 1]))
    return best


def random_history(rng, length):
    level, out = rng.randint(0, 500), []
    for _ in range(length):
        if rng.random() < 0.15:
            out.append(None)
        else:
            level = max(0, level + rng.randint(-60, 80))
            out.append(level)
    return out


def test_rules_L1_L2_L3_L7_on_random_histories(rng):
    for _ in range(1500):
        vesting = rng.randint(1, 6)
        cap = rng.choice([None, None, rng.randint(0, 50)])
        baseline = rng.randint(0, 500)
        history = random_history(rng, rng.randint(0, 40))
        node, effective = core.init_node(baseline), []
        for reading in history:
            before = node
            node = core.step(vesting, cap, before, reading)
            effective.append(node["x"])
            assert node["w"] >= before["w"] and node["h"] >= before["h"]          # L1
            assert baseline <= node["w"] <= node["h"]                             # L1
            assert node["w"] <= max(before["w"], node["x"])                       # L2
            if node["w"] > before["w"]:                                           # L3
                assert len(node["win"]) == vesting + 1 and min(node["win"]) >= node["w"]
            if cap is not None:                                                   # L7
                assert node["h"] <= before["h"] + cap
            if reading is None:
                assert node["w"] == before["w"]          # no reading recognises nothing
        assert node["w"] == reference_recognised(vesting, baseline, effective)
        if cap is not None:
            assert node["h"] <= baseline + len(history) * cap


def test_degrade_then_restore_earns_nothing(rng):
    """L1: whatever the path, readings that never exceed the baseline recognise no gain."""
    for _ in range(800):
        baseline = rng.randint(1, 500)
        history = [rng.choice([None, rng.randint(0, baseline)]) for _ in range(rng.randint(1, 40))]
        node = core.run(rng.randint(1, 5), rng.choice([None, 7]), baseline, history)
        assert node["w"] == baseline and node["h"] == baseline
        assert core.gain({"node": node, "base": baseline}) == 0


# --- 3. The simulator ------------------------------------------------------------------------

def valley():
    doc = load_json("valley_ledger_SYNTHETIC.json")
    return doc["ledger"], doc["readings"], doc["covers"]


def node_row(sim, node_id, period=-1):
    return next(row for row in sim["periods"][period]["nodes"] if row["id"] == node_id)


def test_valley_example_tells_the_whole_story():
    ledger, readings, covers = valley()
    sim = simulate_ledger(ledger, readings, covers)
    assert sim["simulation_only"] is True and all(sim["invariants"].values())
    by_id = {event["id"]: event for event in sim["covers"]}
    # A plantation's gain is refused as cover for old growth, twice over.
    assert by_id["plantation-for-old-growth"]["accepted"] is False
    # Even reference-class gain cannot cover an irreversible node.
    assert by_id["woodland-for-old-growth"]["accepted"] is False
    assert "irreversible" in by_id["woodland-for-old-growth"]["reason"]
    # Restored woodland gain may cover the farm's drawdown in the same basin.
    assert by_id["woodland-for-farm"]["accepted"] is True
    # Gain in another basin is refused.
    assert by_id["other-basin"]["accepted"] is False
    old = node_row(sim, "old-growth")
    assert old["irreversible"] and old["cover_applied_units"] == 0
    assert old["open_obligation_units"] == old["shortfall_units"] > 0
    assert node_row(sim, "farm")["open_obligation_units"] == 0
    valley_basin = next(b for b in sim["final"]["basins"] if b["id"] == "valley")
    assert valley_basin["balanced"] is False
    assert valley_basin["irreversible_open_units"] == old["open_obligation_units"]
    assert next(b for b in sim["final"]["basins"] if b["id"] == "upland")["balanced"] is True
    # The mill is an economic node on the same ledger with the same rules.
    assert next(n for n in sim["nodes"] if n["id"] == "mill")["kind"] == "economic"


def test_standing_complexity_has_no_gain_at_baseline():
    ledger, _, _ = valley()
    sim = simulate_ledger(ledger)
    for row in sim["periods"][0]["nodes"]:
        assert row["gain_units"] == 0 and row["assignable_units"] == 0
        assert row["recognised_units"] == row["reading_units"]
    # No readings at all: nothing is recognised and nothing falls short.
    assert sum(row["gain_units"] for row in sim["final"]["nodes"]) == 0
    assert sim["final"]["balanced"] is True


def random_ledger(rng):
    basins = [{"id": f"b{i}", "vesting_periods": rng.randint(1, 4),
               "restoration_horizon_periods": rng.randint(5, 60)} for i in range(rng.randint(1, 3))]
    nodes = []
    for i in range(rng.randint(2, 9)):
        node = {"id": f"n{i}", "basin": rng.choice(basins)["id"],
                "kind": rng.choice(["ecological", "economic"]),
                "condition_class": rng.randint(1, 5),
                "baseline_k": round(rng.uniform(0, 400), 3),
                "replacement_periods": rng.choice([0, 3, 20, 80, 400])}
        if rng.random() < 0.3:
            node["max_gain_per_period_k"] = round(rng.uniform(0.5, 40), 3)
        nodes.append(node)
    horizon = rng.randint(3, 14)
    ledger = {"ledger_id": "rnd", "horizon_periods": horizon,
              "reserve_bps": rng.choice([0, 1000, 2500, 10000]), "basins": basins, "nodes": nodes}
    readings, level = [], {n["id"]: n["baseline_k"] for n in nodes}
    for period in range(1, horizon + 1):
        for node in nodes:
            if rng.random() < 0.85:
                level[node["id"]] = max(0.0, level[node["id"]] + rng.uniform(-60, 70))
                readings.append({"period": period, "node": node["id"],
                                 "k": round(level[node["id"]], 3)})
    covers = [{"period": rng.randint(1, horizon), "from": rng.choice(nodes)["id"],
               "to": rng.choice(nodes)["id"], "amount_k": round(rng.uniform(0.001, 60), 3)}
              for _ in range(rng.randint(0, 25))]
    return ledger, readings, covers


def test_every_rule_holds_on_random_ledgers(rng):
    accepted = 0
    for _ in range(400):
        ledger, readings, covers = random_ledger(rng)
        # Add attempts sized from a dry run, so that many are plausible; class, basin and
        # irreversibility are left to chance, so both accepted and refused covers occur.
        dry = simulate_ledger(ledger, readings)["final"]["nodes"]
        sources = [row for row in dry if row["assignable_units"] > 0]
        targets = [row for row in dry if row["open_obligation_units"] > 0]
        for _ in range(6):
            if sources and targets:
                src, dst = rng.choice(sources), rng.choice(targets)
                units = min(src["assignable_units"], dst["open_obligation_units"])
                covers.append({"period": ledger["horizon_periods"], "from": src["id"],
                               "to": dst["id"], "amount_k": str(Decimal(units) / 1_000_000)})
        sim = simulate_ledger(ledger, readings, covers)
        assert all(sim["invariants"].values())
        nodes = {n["id"]: n for n in sim["nodes"]}
        horizons = {b["id"]: b["restoration_horizon_periods"] for b in sim["basins"]}
        for event in sim["covers"]:
            if event["accepted"]:
                accepted += 1
                src, dst = nodes[event["from"]], nodes[event["to"]]
                assert src["basin"] == dst["basin"]                               # L5
                assert src["condition_class"] >= dst["condition_class"]           # L5
                assert dst["replacement_periods"] <= horizons[dst["basin"]]       # L6
            else:
                assert event["reason"]
        previous = None
        for period in sim["periods"]:
            total_assigned = sum(row["assigned_units"] for row in period["nodes"])
            total_cover = sum(e["amount_units"] for e in sim["covers"]
                              if e["accepted"] and e["period"] <= period["period"])
            assert total_assigned == total_cover                                  # L4
            for row in period["nodes"]:
                assert row["shortfall_units"] == row["cover_applied_units"] + row["open_obligation_units"]
                assert row["gain_units"] == (row["reserve_units"] + row["assigned_units"]
                                             + row["assignable_units"])
                assert min(row[key] for key in row if key.endswith("_units")) >= 0
                if row["irreversible"]:
                    assert row["cover_applied_units"] == 0                        # L6
                    assert row["open_obligation_units"] == row["shortfall_units"]
            for basin in period["basins"]:
                assert basin["shortfall_units"] == (basin["cover_applied_units"]
                                                    + basin["open_obligation_units"])
                assert basin["balanced"] == (basin["open_obligation_units"] == 0)
            if previous is not None:
                for row, old in zip(period["nodes"], previous["nodes"]):
                    assert row["recognised_units"] >= old["recognised_units"]     # L1
                    assert row["high_water_units"] >= old["high_water_units"]
                    assert row["gain_units"] >= old["gain_units"]
                    assert row["assigned_units"] >= old["assigned_units"]
            previous = period
    assert accepted > 50   # the random ledgers do exercise accepted covers


def test_lower_class_gain_never_reduces_a_higher_class_obligation(rng):
    """L5 over whole histories (Lean: like_for_like_forever)."""
    for _ in range(150):
        ledger, readings, _ = random_ledger(rng)
        top = max(n["condition_class"] for n in ledger["nodes"])
        targets = [n["id"] for n in ledger["nodes"] if n["condition_class"] == top]
        lower = [n["id"] for n in ledger["nodes"] if n["condition_class"] < top]
        if not lower:
            continue
        covers = [{"period": rng.randint(1, ledger["horizon_periods"]), "from": rng.choice(lower),
                   "to": rng.choice(targets), "amount_k": 0.001} for _ in range(30)]
        sim = simulate_ledger(ledger, readings, covers)
        assert not any(event["accepted"] for event in sim["covers"])
        assert simulate_ledger(ledger, readings)["periods"] == [
            {**p, "covers": []} for p in sim["periods"]]


def test_determinism_under_input_order(rng):
    for _ in range(40):
        ledger, readings, covers = random_ledger(rng)
        for index, item in enumerate(readings):      # default ids are positional: pin them
            item["id"] = f"r{index}"
        reference = simulate_ledger(ledger, readings, covers)
        assert canonical_dumps(simulate_ledger(ledger, readings, covers)) == canonical_dumps(reference)
        shuffled, mixed = clone(ledger), clone(readings)
        rng.shuffle(shuffled["nodes"])
        rng.shuffle(shuffled["basins"])
        rng.shuffle(mixed)
        out = simulate_ledger(shuffled, mixed, covers)
        for key in ("periods", "final", "basins", "nodes", "covers", "invariants", "explanation"):
            assert out[key] == reference[key], key


def test_receipt_readings_are_verified_single_use_and_period_bound(woodland_site):
    receipt = make_receipt(woodland_site)
    year = int(woodland_site["observed_at"][:4])
    ledger = {"ledger_id": "r", "horizon_periods": 3,
              "calendar": {"start": f"{year - 1}-01-01", "period_months": 12},
              "basins": [{"id": "b", "vesting_periods": 1, "restoration_horizon_periods": 30}],
              "nodes": [{"id": "wood", "basin": "b", "condition_class": 4, "baseline_k": 0.5,
                         "replacement_periods": 10, "site_id": woodland_site["site_id"]},
                        {"id": "other", "basin": "b", "condition_class": 4, "baseline_k": 0.5,
                         "replacement_periods": 10, "site_id": "another-site"}]}
    period = 1
    sim = simulate_ledger(ledger, [
        {"id": "good", "period": period, "node": "wood", "receipt": receipt},
        {"id": "replay", "period": period, "node": "other", "receipt": receipt},
        {"id": "misdated", "period": 2, "node": "wood", "receipt": receipt},
    ])
    log = {entry["id"]: entry for entry in sim["readings"]}
    assert log["good"]["accepted"] is True and log["good"]["basis"] == "receipt"
    low = receipt["result"]["quantities"]["complexity_score"]["uncertainty"]["ci95"][0]
    assert log["good"]["settled_units"] == int(low * 1_000_000)     # conservative: lower bound
    assert log["replay"]["accepted"] is False
    assert log["misdated"]["accepted"] is False
    tampered = to_plain_json(receipt)
    tampered["result"]["headline"]["complexity_score"] = 999
    bad = simulate_ledger(ledger, [{"period": period, "node": "wood", "receipt": tampered}])
    assert bad["readings"][0]["accepted"] is False
    assert node_row(bad, "wood")["gain_units"] == 0


def test_conservative_settlement_uses_the_lower_bound():
    ledger = {"ledger_id": "c", "horizon_periods": 2,
              "basins": [{"id": "b", "vesting_periods": 1, "restoration_horizon_periods": 30}],
              "nodes": [{"id": "n", "basin": "b", "condition_class": 3, "baseline_k": 10,
                         "replacement_periods": 5}]}
    sim = simulate_ledger(ledger, [{"period": 1, "node": "n", "k": 14, "k_low": 12},
                                   {"period": 2, "node": "n", "k": 14, "k_low": 12}])
    assert node_row(sim, "n")["recognised_units"] == 12_000_000


@pytest.mark.parametrize("mutate,message", [
    (lambda l, r, c: l.update(schema="vef-ledger/9"), "schema"),
    (lambda l, r, c: l["nodes"][0].update(basin="nowhere"), "unknown basin"),
    (lambda l, r, c: l["nodes"][0].update(condition_class=6), "condition_class"),
    (lambda l, r, c: l["nodes"][0].update(baseline_k=-1), "negative"),
    (lambda l, r, c: l["nodes"].append(clone(l["nodes"][0])), "duplicate node"),
    (lambda l, r, c: l.update(reserve_bps=10001), "reserve_bps"),
    (lambda l, r, c: l.update(price=1), "unknown key"),
    (lambda l, r, c: r.append({"period": 0, "node": "farm", "k": 1}), "period"),
    (lambda l, r, c: r.append({"period": 1, "node": "ghost", "k": 1}), "unknown node"),
    (lambda l, r, c: r.append(clone(r[0])), "duplicate|already has a reading"),
    (lambda l, r, c: r.append({"period": 6, "node": "farm", "k": 1, "k_low": 2}), "k_low"),
    (lambda l, r, c: r.append({"period": 6, "node": "farm", "k": 1, "basis": "measured"}), "hypothetical"),
    (lambda l, r, c: c.append({"period": 1, "from": "farm", "to": "ghost", "amount_k": 1}), "unknown node"),
    (lambda l, r, c: c.append({"period": 1, "from": "farm", "to": "mill", "amount_k": 0}), "at least one"),
])
def test_malformed_input_is_rejected(mutate, message):
    ledger, readings, covers = valley()
    mutate(ledger, readings, covers)
    with pytest.raises(LedgerSpecError, match=message):
        simulate_ledger(ledger, readings, covers)


def test_labels_and_vocabulary():
    from test_docs_and_vocabulary import FORBIDDEN
    ledger, readings, covers = valley()
    sim = simulate_ledger(ledger, readings, covers)
    assert sim["uses_intelligence_bound"] is True      # the example declares one bound basis
    assert "conjecture" in sim["explanation"]
    assert sim["labels"]["intelligence_bound"] == "conjecture"
    plain = clone(ledger)
    for node in plain["nodes"]:
        node["replacement_basis"] = "declared"
        node.pop("gain_ceiling_basis", None)
    quiet = simulate_ledger(plain, readings, covers)
    assert quiet["uses_intelligence_bound"] is False and "conjecture" not in quiet["explanation"]
    for text in (sim["explanation"], quiet["explanation"], LEDGER_NOTICE,
                 json.dumps(to_plain_json(sim["covers"]))):
        assert "legal review before money moves" in text or text.startswith("[")
        for pattern in FORBIDDEN:
            assert not re.search(pattern, text, flags=re.IGNORECASE), pattern


def test_example_file_is_marked_synthetic():
    assert (DATA / "valley_ledger_SYNTHETIC.json").is_file()
    assert "SYNTHETIC" in load_json("valley_ledger_SYNTHETIC.json")["ledger"]["name"]


# --- Measures beside the ledger --------------------------------------------------------------

def test_distinct_complexity_bounds_and_redundancy(rng):
    one = distinct_complexity([{"id": "a", "k": 7}])
    assert one["distinct_complexity"] == 7 and one["redundancy_fraction"] == 0
    # A thousand-hectare monoculture as ten identical patches adds nothing beyond the first.
    patches = [{"id": f"p{i}", "k": 20} for i in range(10)]
    same = [{"a": f"p{i}", "b": f"p{j}", "similarity": 1} for i in range(10) for j in range(i + 1, 10)]
    assert distinct_complexity(patches, same)["distinct_complexity"] == 20
    none = [{**pair, "similarity": 0} for pair in same]
    assert distinct_complexity(patches, none)["distinct_complexity"] == 200
    # Unlisted pairs count as redundant, with a warning.
    silent = distinct_complexity(patches)
    assert silent["distinct_complexity"] == 20 and silent["warnings"]
    for _ in range(300):
        n = rng.randint(1, 8)
        items = [{"id": f"q{i}", "k": round(rng.uniform(0, 90), 2)} for i in range(n)]
        sims = [{"a": f"q{i}", "b": f"q{j}", "similarity": round(rng.random(), 3)}
                for i in range(n) for j in range(i + 1, n)]
        out = distinct_complexity(items, sims)
        ks = [float(item["k"]) for item in items]
        assert max(ks) - 1e-9 <= float(out["distinct_complexity"]) <= sum(ks) + 1e-9
        rng.shuffle(items)
        rng.shuffle(sims)
        assert distinct_complexity(items, sims) == out
        # An exact copy of an existing patch adds nothing.
        copy_of = items[0]["id"]
        extra = [{"a": "copy", "b": copy_of, "similarity": 1}] + [
            {"a": "copy", "b": other["id"], "similarity": next(
                (s["similarity"] for s in sims if {s["a"], s["b"]} == {copy_of, other["id"]}), 1)}
            for other in items if other["id"] != copy_of]
        with_copy = distinct_complexity(
            items + [{"id": "copy", "k": next(i["k"] for i in items if i["id"] == copy_of)}],
            sims + extra)
        assert abs(float(with_copy["distinct_complexity"]) - float(out["distinct_complexity"])) < 1e-6
    with pytest.raises(LedgerSpecError):
        distinct_complexity([{"id": "a", "k": 1}, {"id": "b", "k": 1}],
                            [{"a": "a", "b": "b", "similarity": 1.5}])


def test_flow_diagnostics_known_cases():
    chain = flow_diagnostics({"nodes": ["a", "b", "c"], "inputs": {"a": 10}, "outputs": {"c": 10},
                              "flows": [{"from": "a", "to": "b", "value": 10},
                                        {"from": "b", "to": "c", "value": 10}]})
    assert chain["finn_cycling_index"] == 0          # a linear chain recirculates nothing
    assert chain["degree_of_order"] == 1 and chain["robustness"] == 0     # fully ordered: brittle
    loop = flow_diagnostics({"nodes": ["a", "b"], "inputs": {"a": 1}, "outputs": {"b": 1},
                             "flows": [{"from": "a", "to": "b", "value": 2},
                                       {"from": "b", "to": "a", "value": 1}]})
    assert abs(float(loop["finn_cycling_index"]) - 0.5) < 1e-9          # analytic value
    assert not loop["warnings"]
    tight = flow_diagnostics({"nodes": ["a", "b"], "inputs": {"a": 1}, "outputs": {"b": 1},
                              "flows": [{"from": "a", "to": "b", "value": 100},
                                        {"from": "b", "to": "a", "value": 99}]})
    assert float(tight["finn_cycling_index"]) > 0.98
    assert 0 < float(loop["robustness"]) <= 1
    closed = flow_diagnostics({"nodes": ["a", "b"],
                               "flows": [{"from": "a", "to": "b", "value": 1},
                                         {"from": "b", "to": "a", "value": 1}]})
    assert closed["finn_cycling_index"] is None and closed["warnings"]
    unbalanced = flow_diagnostics({"nodes": ["a", "b"], "inputs": {"a": 5}, "outputs": {"b": 1},
                                   "flows": [{"from": "a", "to": "b", "value": 5}]})
    assert unbalanced["warnings"]
    with pytest.raises(LedgerSpecError):
        flow_diagnostics({"nodes": ["a"], "flows": [{"from": "a", "to": "a", "value": 1}]})


def test_replacement_time_is_labelled_conjecture():
    out = replacement_periods_from_bound("1e12", "100", "31557600")
    assert out["value"] == 317 and out["status"] == "conjecture"   # ceil(1e12 / (100 * 31557600))
    assert "conjecture" in out["notes"]
    with pytest.raises(LedgerSpecError):
        replacement_periods_from_bound(1, 0, 1)


# --- MCP tool and CLI ------------------------------------------------------------------------

def test_mcp_tool_and_cli(capsys):
    pytest.importorskip("mcp.server.mcpserver", reason="standalone vef-mcp server needs mcp 2.x")
    from viridis_eco_funding.cli import main
    from viridis_eco_funding.mcp_server import build_server

    ledger, readings, covers = valley()
    server = build_server()
    result = asyncio.run(server.call_tool("simulate_ledger", {
        "ledger": ledger, "readings": readings, "covers": covers}))
    assert not result.is_error
    out = json.loads(result.content[0].text)
    assert out["simulation_only"] is True and "conjecture" in out["explanation"]
    assert all(out["invariants"].values())
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="horizon_periods"):
        asyncio.run(server.call_tool("simulate_ledger", {"ledger": {"ledger_id": "x"}}))
    tool = next(t for t in asyncio.run(server.list_tools()) if t.name == "simulate_ledger")
    assert tool.annotations.read_only_hint is True and tool.annotations.idempotent_hint is True

    assert main(["ledger", str(DATA / "valley_ledger_SYNTHETIC.json")]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["final"] == out["final"]


def test_economic_gain_never_covers_ecological_loss():
    """L5, same kind: the economy balances against the ecological ledger. A farm's or a
    town's recognised gain cannot retire a woodland's shortfall, whatever the classes."""
    spec = {"schema": "vef-ledger/0.1", "ledger_id": "kinds", "horizon_periods": 4,
            "basins": [{"id": "b", "vesting_periods": 1, "restoration_horizon_periods": 50}],
            "nodes": [
                {"id": "town", "basin": "b", "kind": "economic", "condition_class": 5,
                 "baseline_k": 10, "replacement_periods": 5},
                {"id": "woods", "basin": "b", "kind": "ecological", "condition_class": 3,
                 "baseline_k": 10, "replacement_periods": 20}]}
    readings = [{"id": f"t{p}", "period": p, "node": "town", "k": 14} for p in (1, 2, 3, 4)] + \
               [{"id": f"w{p}", "period": p, "node": "woods", "k": 8} for p in (3, 4)]
    covers = [{"id": "c", "period": 4, "from": "town", "to": "woods", "amount_k": 1}]
    from viridis_eco_funding import simulate_ledger
    result = simulate_ledger(spec, readings, covers)
    assert result["covers"][0]["accepted"] is False
    assert "economic gain never answers" in result["covers"][0]["reason"]
    assert all(result["invariants"].values())
