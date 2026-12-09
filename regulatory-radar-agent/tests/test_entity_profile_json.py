"""EP1: entity_profile sent as a JSON string (HTTP/A2A callers).

EP1a A JSON-object string gives exactly the same assessment as the object.
EP1b A string that is not a JSON object is still refused, field entity_profile,
     and the refusal carries an example object.
EP1c A JSON-object string is validated like an object: unknown fields and bad
     values are still refused (no loosening).
"""
import json

from src.core import RegulatoryRadarCore

ENTITY = {"entity_form": "corporation", "formed_under_us_law": True,
          "does_business_in_california": True, "exemption": "none"}
BASE = {"action": "assess", "company_name": "Acme", "sector": "manufacturing",
        "jurisdiction": "california", "annual_revenue_usd": 2_000_000_000,
        "prior_year_revenue_usd": 1_500_000_000, "disclosures": []}


def _strip(result):
    out = dict(result)
    out.pop("assessment_date", None)
    return out


async def test_EP1a_json_string_equals_object():
    core = RegulatoryRadarCore()
    as_obj = await core.process({**BASE, "entity_profile": ENTITY})
    as_str = await core.process({**BASE, "entity_profile": json.dumps(ENTITY)})
    assert as_obj["status"] == "success", as_obj
    assert as_str["status"] == "success", as_str
    assert _strip(as_str["result"]) == _strip(as_obj["result"])
    assert as_str["result"]["entity_profile"] == ENTITY


async def test_EP1b_non_object_strings_still_refused_with_example():
    core = RegulatoryRadarCore()
    for bad in ("public corporation", "[1, 2]", "{not json", "", "42"):
        r = await core.process({**BASE, "entity_profile": bad})
        assert r["status"] == "error", (bad, r)
        assert r.get("field") == "entity_profile", r
        assert "entity_form" in json.dumps(r), r


async def test_EP1c_string_profile_is_still_validated():
    core = RegulatoryRadarCore()
    r = await core.process({**BASE, "entity_profile": json.dumps({"color": "red"})})
    assert r["status"] == "error" and r.get("field") == "entity_profile", r
    r = await core.process({**BASE, "entity_profile": json.dumps(
        {**ENTITY, "formed_under_us_law": "yes"})})
    assert r["status"] == "error", r
    assert r.get("field") == "entity_profile.formed_under_us_law", r
