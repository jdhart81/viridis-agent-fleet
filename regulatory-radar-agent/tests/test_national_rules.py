"""National rules for Australia, Canada, Japan, Singapore and UK issuers.

NR1 every accepted jurisdiction has rules of its own; NR2 official source and
check date; NR3 size-limited rules are gated and never counted from a name
alone; NR4 paused, voluntary or announced items never read as binding; NR5
dated entries name what the date assumes. RH3: the emissions handoff says
where the ledger has no factors. G6: a gate this tool cannot test stays
unconfirmed and hands back the test.
"""
import asyncio
import json
from datetime import datetime
from urllib.parse import urlparse

import pytest

from src.applicability import UNCONFIRMED, describe_gate, evaluate_gate
from src.core import (Jurisdiction, Regulation, RegulatoryRadarCore, Sector,
                      obligation_class)
from src.data.national_rules import CHECKED, build_national_rules

NATIONAL = build_national_rules(Regulation, Jurisdiction, Sector, datetime)
OFFICIAL = {
    "www.asic.gov.au", "cer.gov.au", "www.canada.ca", "www.osfi-bsif.gc.ca",
    "www.securities-administrators.ca", "www.frascanada.ca", "www.fsa.go.jp",
    "www.meti.go.jp", "policies.env.go.jp", "www.acra.gov.sg",
    "www.nea.gov.sg", "www.fca.org.uk",
}
NOT_IN_FORCE = {"canada-csa-climate-disclosure", "canada-cssb-standards",
                "singapore-large-nonlisted-climate"}


def run(payload):
    out = asyncio.run(RegulatoryRadarCore().process(payload))
    assert out["status"] == "success", out
    return out


@pytest.mark.parametrize("place", [j.value for j in Jurisdiction])
def test_nr1_every_accepted_place_has_its_own_rules(place):
    rows = run({"action": "scan", "jurisdiction": place})["regulations"]
    assert [r for r in rows if r["jurisdiction"] == place], place


@pytest.mark.parametrize("place,wanted", [
    ("ca", {"canada-ghgrp-2026", "canada-osfi-b15",
            "canada-csa-climate-disclosure", "canada-cssb-standards"}),
    ("au", {"australia-climate-report-group1", "australia-climate-report-group2",
            "australia-climate-report-group3", "australia-nger"}),
    ("jp", {"japan-ssbj-3-trillion", "japan-ssbj-1-trillion", "japan-gx-ets",
            "japan-ghg-reporting"}),
    ("sg", {"singapore-sgx-climate", "singapore-large-nonlisted-climate",
            "singapore-carbon-tax"}),
    ("uk", {"uk-fca-srs-2027"}),
])
def test_nr1_scan_returns_the_national_rules(place, wanted):
    rows = run({"action": "scan", "jurisdiction": place})["regulations"]
    assert wanted <= {r["id"] for r in rows}
    # and nowhere else
    other = "us" if place != "us" else "eu"
    assert not wanted & {r["id"] for r in run(
        {"action": "scan", "jurisdiction": other})["regulations"]}


@pytest.mark.parametrize("rule", NATIONAL.values(), ids=list(NATIONAL))
def test_nr2_official_source_and_check_date(rule):
    url = urlparse(rule.resource_link)
    assert url.scheme == "https" and url.netloc in OFFICIAL, rule.resource_link
    assert rule.source_verified_on == CHECKED
    assert rule.scope_note and rule.requirements and rule.standards


@pytest.mark.parametrize("rule", NATIONAL.values(), ids=list(NATIONAL))
def test_nr3_nr4_binding_means_gated_and_the_rest_is_context(rule):
    if rule.id in NOT_IN_FORCE:
        assert obligation_class(rule) != "binding"
        assert rule.applicability_gate is None
    else:
        assert obligation_class(rule) == "binding"
        assert rule.applicability_gate["confirm_scope"]
        assert rule.applicability_gate["citation"]


def test_nr4_paused_and_announced_are_not_enforceable_not_voluntary():
    assert obligation_class(NATIONAL["canada-csa-climate-disclosure"]) == "not_enforceable"
    assert obligation_class(NATIONAL["singapore-large-nonlisted-climate"]) == "not_enforceable"
    assert obligation_class(NATIONAL["canada-cssb-standards"]) == "voluntary"


@pytest.mark.parametrize("rule", NATIONAL.values(), ids=list(NATIONAL))
def test_nr5_dates_say_what_they_are(rule):
    assert (rule.reporting_deadline is None) == (rule.date_type == "none")
    if "year_end" in rule.date_type:
        assert "date shown" in rule.scope_note and "year end" in rule.scope_note


@pytest.mark.parametrize("rule_id,effective,deadline", [
    ("australia-climate-report-group2", "2026-07-01", "2027-09-30"),
    ("australia-climate-report-group3", "2027-07-01", "2028-09-30"),
    ("australia-nger", "2008-07-01", "2027-10-31"),
    ("canada-ghgrp-2026", "2026-01-01", "2027-06-01"),
    ("japan-ssbj-3-trillion", "2026-02-20", "2027-06-30"),
    ("japan-ssbj-1-trillion", "2026-02-20", "2028-06-30"),
    ("japan-gx-ets", "2026-04-01", "2027-09-30"),
    ("japan-ghg-reporting", "2006-04-01", "2027-07-31"),
    ("singapore-carbon-tax", "2019-01-01", "2027-06-30"),
    ("uk-fca-srs-2027", "2027-01-01", None),
])
def test_dates_as_read_at_the_source(rule_id, effective, deadline):
    rule = NATIONAL[rule_id]
    assert rule.effective_date.date().isoformat() == effective
    got = rule.reporting_deadline
    assert (got.date().isoformat() if got else None) == deadline


def test_australian_group3_uses_the_december_2026_thresholds():
    note = NATIONAL["australia-climate-report-group3"].scope_note
    for fact in ("A$100 million or more (was A$50 million)",
                 "A$50 million or more (was A$25 million)", "100 or more",
                 "disallowed"):
        assert fact in note, fact


@pytest.mark.parametrize("place", ["au", "ca", "jp", "sg"])
def test_nr3_assessment_never_claims_an_untested_obligation(place):
    result = run({"action": "assess", "company_name": "Acme", "sector": "energy",
                  "jurisdiction": place})["result"]
    json.dumps(result)
    assert result["binding_obligations_assessed"] == 0 and result["gaps"] == []
    assert result["overall_compliance_level"] == "undetermined"
    assert result["compliance_percentage"] is None
    rows = result["applicability_unconfirmed"]
    assert rows and all(r["confirm_scope"] and r["action"].startswith(
        "Confirm applicability: binding only for: ") for r in rows)
    assert "supply" not in result["summary"]
    assert "size, listing or emissions test" in result["summary"]


def test_a_bank_guideline_shows_for_financial_services_only():
    ids = lambda sector: {r["id"] for r in run({
        "action": "scan", "jurisdiction": "canada", "sector": sector})["regulations"]}
    assert "canada-osfi-b15" in ids("financial_services")
    assert "canada-osfi-b15" not in ids("energy")


def test_g6_gate_stays_unconfirmed_and_returns_the_test():
    verdict = evaluate_gate({"confirm_scope": "100 or more employees"}, 5e9, 5e9)
    assert verdict["status"] == UNCONFIRMED and verdict["missing_inputs"] == []
    assert verdict["confirm_scope"] == "100 or more employees"
    assert describe_gate({"confirm_scope": "x"}) == "binding only for: x"


def test_csrd_from_2027_carries_the_adopted_size_test():
    db = RegulatoryRadarCore().db.regulations
    rule = db["csrd-wave2-delayed-2028"]
    assert rule.effective_date == datetime(2027, 1, 1)
    assert "EUR 450 million" in rule.scope_note.replace("\n", " ")
    assert "1,000 employees" in rule.scope_note
    assert "450 million" in rule.applicability_gate["confirm_scope"]
    result = run({"action": "assess", "company_name": "Acme",
                  "sector": "manufacturing", "jurisdiction": "eu"})["result"]
    assert "csrd-wave2-delayed-2028" in {
        r["regulation_id"] for r in result["applicability_unconfirmed"]}


@pytest.mark.parametrize("place,noted", [
    ("au", True), ("ca", True), ("jp", True), ("sg", True), ("eu", True),
    ("us", False), ("california", False), ("uk", False)])
def test_rh3_handoff_says_where_the_ledger_has_no_factors(place, noted):
    step = run({"action": "scan", "jurisdiction": place})["next_calls"][0]
    assert ("coverage_note" in step) is noted


@pytest.mark.parametrize("place", ["au", "ca", "jp", "sg"])
def test_a_year_ahead_shows_a_dated_national_change(place, monkeypatch):
    import src.core as core

    class Fixed(datetime):
        @classmethod
        def utcnow(cls):
            return cls(2026, 12, 28)
    monkeypatch.setattr(core, "datetime", Fixed)
    out = run({"action": "monitor_changes", "jurisdiction": place,
               "lookback_days": 365})
    changes = out.get("result", out)["changes"]
    mine = [c for c in changes if c["regulation_id"] in NATIONAL]
    assert mine and all(c["source_url"] for c in mine)


def test_short_names_are_distinct():
    """The hosted summary shows the part of a name before the dash."""
    short = [r.name.split(" — ")[0] for r in NATIONAL.values()]
    assert len(short) == len(set(short))


@pytest.mark.parametrize("place", [j.value for j in Jurisdiction])
def test_a7_assessment_dates_carry_their_conditions(place):
    """A date that assumes a year end says so wherever it is shown."""
    result = run({"action": "assess", "company_name": "Acme",
                  "sector": "energy", "jurisdiction": place})["result"]
    known = {r.id: r for r in RegulatoryRadarCore().db.regulations.values()}
    rows = (result["applicability_unconfirmed"] + result["out_of_scope"]
            + result["applicable_regulations"])
    for row in rows:
        rule = known[row.get("regulation_id") or row["id"]]
        assert row["date_type"] == rule.date_type
        assert row["scope_note"] == rule.scope_note
    if place == "jp":
        dated = [r for r in rows if r.get("regulation_id") == "japan-ssbj-3-trillion"]
        assert "31 March 2027 year end" in dated[0]["scope_note"]


@pytest.mark.parametrize("action", ["scan", "assess", "monitor_changes"])
@pytest.mark.parametrize("place", ["au", "jp"])
def test_a8_every_answer_states_the_assumed_year_end(place, action):
    """Pages show the first 400 characters of a note, so it must be in them."""
    extra = {"scan": {}, "monitor_changes": {"lookback_days": 365},
             "assess": {"company_name": "Acme", "sector": "energy"}}[action]
    out = run({"action": action, "jurisdiction": place, **extra})
    rows = {"scan": lambda: out["regulations"],
            "monitor_changes": lambda: out["changes"],
            "assess": lambda: out["result"]["applicability_unconfirmed"]
            + out["result"]["applicable_regulations"]}[action]()
    assumed = [r for r in rows if "year_end" in (r.get("date_type") or "")]
    assert len({r.get("regulation_id") or r["id"] for r in assumed}) == 2
    for row in assumed:
        day, month, year = row["date_type"].split("_for_")[1].split("_")[:3]
        assert f"{day} {month.title()} {year} year end" in row["scope_note"][:400]
