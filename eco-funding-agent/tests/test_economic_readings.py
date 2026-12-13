"""Economic node readings (vef-econ/0.1, draft) and their place in the Standing Ledger."""

from __future__ import annotations

import json
import math
from decimal import Decimal
from pathlib import Path

import pytest

from viridis_eco_funding import simulate_ledger
from viridis_eco_funding.ledger.economic import EconomicDataError, zbp_reading

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"
ZBP = json.loads((DATA / "mrv_zbp_sectors.json").read_text())


def rows(year):
    return ZBP["years"][str(year)]


def test_hand_computed_value():
    toy = [{"zip": "1", "naics": "------", "est": 10},
           {"zip": "1", "naics": "23----", "est": 5}, {"zip": "1", "naics": "44----", "est": 5}]
    assert zbp_reading(toy, "1")["effective_sectors"] == Decimal("2.000")
    one = [{"zip": "1", "naics": "------", "est": 7}, {"zip": "1", "naics": "23----", "est": 7}]
    assert zbp_reading(one, "1")["effective_sectors"] == Decimal("1.000")


def test_small_and_withheld_sectors_are_pooled():
    toy = [{"zip": "1", "naics": "------", "est": 12},
           {"zip": "1", "naics": "23----", "est": 6}, {"zip": "1", "naics": "44----", "est": 4},
           {"zip": "1", "naics": "72----", "est": 2}]  # 72 is below 3, so pooled
    r = zbp_reading(toy, "1")
    assert r["sectors_kept"] == 2 and r["pooled_establishments"] == 2
    expected = math.exp(-sum(p * math.log(p) for p in (6 / 12, 4 / 12, 2 / 12)))
    assert abs(float(r["effective_sectors"]) - expected) < 0.001


def test_2018_publication_change_is_not_read_as_a_collapse():
    """From 2018 Census withholds small cells. A raw sector count drops by a third in Warren
    and Moretown that year; the pooled reading moves by under 10 per cent."""
    for zip_code in ("05674", "05660"):
        raw_2016 = sum(1 for r in rows(2016) if r["zip"] == zip_code and r["naics"] != "------")
        raw_2018 = sum(1 for r in rows(2018) if r["zip"] == zip_code and r["naics"] != "------")
        assert raw_2018 <= raw_2016 * 0.7
        a = zbp_reading(rows(2016), zip_code)["effective_sectors"]
        b = zbp_reading(rows(2018), zip_code)["effective_sectors"]
        assert abs(b - a) / a < Decimal("0.1")


def test_label_and_unit():
    r = zbp_reading(rows(2023), "05673")
    assert r["status"] == "draft" and r["unit"] == "effective sectors"
    assert "nothing ecological" in r["notice"]


def test_deterministic():
    assert zbp_reading(rows(2020), "05674") == zbp_reading(json.loads(json.dumps(rows(2020))), "05674")


@pytest.mark.parametrize("bad", [
    [],
    [{"zip": "1", "naics": "23----", "est": 3}],
    [{"zip": "1", "naics": "------", "est": 2}, {"zip": "1", "naics": "23----", "est": 3}],
    [{"zip": "1", "naics": "------", "est": "N"}],
])
def test_bad_rows_rejected(bad):
    with pytest.raises(EconomicDataError):
        zbp_reading(bad, "1")


def test_example_ledger_matches_its_source_and_keeps_the_rules():
    example = json.loads((DATA / "mrv_economy_ledger.json").read_text())
    by_id = {r["id"]: r for r in example["readings"]}
    for node in example["ledger"]["nodes"]:
        zip_code = node["name"].split("ZIP ")[1].rstrip(")")
        assert Decimal(str(node["baseline_k"])) == zbp_reading(rows(2012), zip_code)["effective_sectors"]
        assert Decimal(str(by_id[f"{node['id']}-2023"]["k"])) == \
            zbp_reading(rows(2023), zip_code)["effective_sectors"]
    result = simulate_ledger(example["ledger"], example["readings"], example["covers"])
    assert all(result["invariants"].values())
    final = {n["id"]: n for n in result["final"]["nodes"]}
    assert final["warren"]["open_obligation_units"] > 0     # Warren's mix narrowed after 2018
    assert final["moretown"]["gain_units"] > 0              # Moretown's widened and held
