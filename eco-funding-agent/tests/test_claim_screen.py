"""Claim screen (vef-claim/0.1): every verdict comes from the open ledger, with no new math."""

from __future__ import annotations

import copy
import inspect
import re

import pytest

from viridis_eco_funding import ClaimSpecError, screen_claim, simulate_ledger
from viridis_eco_funding.ledger import screen as screen_mod
from viridis_eco_funding.canonical import canonical_dumps, to_canonical_data

BASE = {
    "schema": "vef-claim/0.1", "claim_id": "wetland-for-clearing", "horizon_periods": 4,
    "claim_period": 4, "claimed_k": 5,
    "basins": [{"id": "b", "vesting_periods": 2, "restoration_horizon_periods": 50}],
    "source": {"id": "wetland", "basin": "b", "condition_class": 4, "baseline_k": 20,
               "replacement_periods": 30,
               "readings": [{"period": 1, "k": 24}, {"period": 2, "k": 26},
                            {"period": 3, "k": 27}, {"period": 4, "k": 27}]},
    "target": {"id": "cleared", "basin": "b", "condition_class": 3, "baseline_k": 30,
               "replacement_periods": 40,
               "readings": [{"period": 3, "k": 22}, {"period": 4, "k": 22}]},
}


def claim(**changes):
    c = copy.deepcopy(BASE)
    for path, value in changes.items():
        obj = c
        *head, last = path.split("__")
        for key in head:
            obj = obj[key]
        obj[last] = value
    return c


def failed(result):
    return {f["check"] for f in result["findings"] if not f["passed"]}


def test_admissible_claim():
    r = screen_claim(BASE)
    assert r["verdict"] == "admissible" and not failed(r)
    assert r["claimed_units"] == 5_000_000 and r["admissible_units"] == 5_400_000
    assert r["screening_only"] is True


def test_degrade_then_restore_earns_nothing():
    r = screen_claim(claim(source__readings=[{"period": p, "k": k} for p, k in
                                              ((1, 10), (2, 15), (3, 20), (4, 20))]))
    assert r["verdict"] == "not admissible" and r["admissible_units"] == 0
    assert "source has recognised gain at the claim period" in failed(r)


def test_gain_that_has_not_persisted_earns_nothing():
    r = screen_claim(claim(source__readings=[{"period": 4, "k": 40}]))
    assert r["verdict"] == "not admissible"
    assert "source has recognised gain at the claim period" in failed(r)


def test_plantation_cannot_answer_for_better_land():
    r = screen_claim(claim(source__condition_class=2))
    assert r["verdict"] == "not admissible" and r["admissible_units"] == 0
    assert "like for like (source class at least the target's)" in failed(r)


def test_other_basin_cannot_answer():
    c = claim(target__basin="far")
    c["basins"].append({"id": "far", "vesting_periods": 2, "restoration_horizon_periods": 50})
    r = screen_claim(c)
    assert r["verdict"] == "not admissible" and "same basin" in failed(r)


def test_irreplaceable_target_is_never_covered():
    r = screen_claim(claim(target__replacement_periods=300))
    assert r["verdict"] == "not admissible"
    assert "target can be rebuilt within the restoration horizon" in failed(r)


def test_over_claim_is_partly_admissible():
    r = screen_claim(claim(claimed_k=50))
    assert r["verdict"] == "partly admissible" and r["admissible_units"] == 5_400_000


def test_nothing_to_cover():
    r = screen_claim(claim(target__readings=[{"period": 4, "k": 30}]))
    assert r["verdict"] == "not admissible"
    assert "target has an uncovered shortfall at the claim period" in failed(r)


def test_admissible_amount_is_accepted_by_the_ledger():
    for c in (BASE, claim(claimed_k=50)):
        r = screen_claim(c)
        again = screen_claim(claim(**{"claimed_k": r["admissible_units"] / 1_000_000}))
        assert again["verdict"] == "admissible"


def test_results_are_the_open_ledgers_own():
    r = screen_claim(BASE)
    spec = {"schema": "vef-ledger/0.1", "ledger_id": "wetland-for-clearing",
            "name": "claim wetland-for-clearing", "horizon_periods": 4, "period_label": "period",
            "reserve_bps": 1000,
            "basins": [{"name": "b", "id": "b", "vesting_periods": 2,
                        "restoration_horizon_periods": 50}],
            "nodes": [{k: v for k, v in BASE["source"].items() if k != "readings"} | {"kind": "ecological"},
                      {k: v for k, v in BASE["target"].items() if k != "readings"} | {"kind": "ecological"}]}
    readings = ([{"id": f"source-reading-{i}", **x, "node": "wetland"}
                 for i, x in enumerate(BASE["source"]["readings"])]
                + [{"id": f"target-reading-{i}", **x, "node": "cleared"}
                   for i, x in enumerate(BASE["target"]["readings"])])
    direct = to_canonical_data(simulate_ledger(spec, readings, []))
    assert canonical_dumps(r["ledger_without_claim"]) == canonical_dumps(direct)


def test_screen_adds_no_ledger_math():
    src = inspect.getsource(screen_mod)
    assert "core." not in src and "from . import core" not in src
    assert len(re.findall(r"\bmin\(", src)) == 1  # the admissible amount: the lesser of two ledger rows


def test_deterministic():
    assert canonical_dumps(screen_claim(BASE)) == canonical_dumps(screen_claim(copy.deepcopy(BASE)))


@pytest.mark.parametrize("change", [
    {"schema": "x"}, {"claim_period": 9}, {"claim_period": 0}, {"extra": 1},
    {"source__id": "cleared"}, {"basins": []}, {"claimed_k": -1},
])
def test_bad_claims_rejected(change):
    with pytest.raises(ClaimSpecError):
        screen_claim(claim(**change))


def test_notice_and_vocabulary():
    from test_docs_and_vocabulary import FORBIDDEN

    r = screen_claim(BASE)
    assert "SCREENING ONLY" in r["notice"] and "legal review" in r["notice"]
    text = canonical_dumps(r)
    for pattern in FORBIDDEN:
        assert not re.search(pattern, text, flags=re.IGNORECASE), pattern


def test_economic_source_cannot_answer_for_ecological_loss():
    r = screen_claim(claim(source__kind="economic"))
    assert r["verdict"] == "not admissible" and r["admissible_units"] == 0
    assert "economic gain never answers for ecological loss" in failed(r)
