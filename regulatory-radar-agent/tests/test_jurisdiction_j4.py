"""J4: ISO codes for a place inside a covered jurisdiction read like its name.

I1  a US state's ISO 3166-2 code ("US-CO", "us-tx", "US-GA") reads as the US,
    with the same input_read_as note as the state's full name, and returns
    exactly the rules the full name returns
I2  an EU member's ISO 3166-1 alpha-2 code ("FR", "it", "EL") reads as the EU,
    with the note, and returns exactly the rules the full name returns
I3  "US-CA" is still California, "CA" is still Canada
I4  codes that name two places ("DE" Germany/Delaware, "MT" Malta/Montana,
    "CO" Colorado/Colombia) and unknown codes are still refused
I5  the free-call preflight and the engine agree on every case
"""
import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from src import core  # noqa: E402
from src.validation import normalize_jurisdiction  # noqa: E402

ENGINE = core.RegulatoryRadarCore()


def run(action="scan", **request):
    return asyncio.run(ENGINE.process({"action": action, **request}))


def ids(response):
    regs = response.get("regulations") or (response.get("data") or {}).get("regulations") or []
    return [r.get("id") or r.get("name") for r in regs]


@pytest.mark.parametrize("code,name", [
    ("US-CO", "Colorado"), ("us-tx", "Texas"), ("US-NY", "New York"),
    ("US-DC", "District of Columbia"), ("US-WA", "Washington"),
])
def test_i1_us_state_codes(code, name):
    assert normalize_jurisdiction(code) == "us"
    got, full = run(jurisdiction=code), run(jurisdiction=name)
    assert got["status"] != "error"
    assert ids(got) == ids(full) == ids(run(jurisdiction="us"))
    assert got["input_read_as"]["jurisdiction"]["read_as"] == "us"
    assert got["input_read_as"]["jurisdiction"]["note"] == \
        full["input_read_as"]["jurisdiction"]["note"]


def test_i1_georgia_code_is_the_us_state():
    got = run(jurisdiction="US-GA")
    assert got["status"] != "error"
    assert got["input_read_as"]["jurisdiction"]["read_as"] == "us"


@pytest.mark.parametrize("code,name", [
    ("FR", "France"), ("it", "Italy"), ("ES", "Spain"), ("NL", "Netherlands"),
    ("EL", "Greece"), ("GR", "Greece"),
])
def test_i2_eu_member_codes(code, name):
    assert normalize_jurisdiction(code) == "eu"
    got, full = run(jurisdiction=code), run(jurisdiction=name)
    assert got["status"] != "error"
    assert ids(got) == ids(full) == ids(run(jurisdiction="eu"))
    assert got["input_read_as"]["jurisdiction"]["read_as"] == "eu"


def test_i3_california_and_canada_unchanged():
    assert normalize_jurisdiction("US-CA") == "california"
    assert normalize_jurisdiction("CA") == "ca"
    assert run(jurisdiction="US-CA").get("input_read_as") is None


@pytest.mark.parametrize("given", ["DE", "MT", "CO", "US-XX", "ZZ", "us-"])
def test_i4_ambiguous_or_unknown_codes_are_refused(given):
    got = run(jurisdiction=given)
    assert got["status"] == "error"


@pytest.mark.parametrize("given", ["US-CO", "FR", "DE", "CO", "US-XX"])
def test_i5_preflight_and_engine_agree(given):
    readable = core._readable_scope({"action": "scan", "jurisdiction": given})
    assert readable == (run(jurisdiction=given)["status"] != "error")


def test_monitor_changes_reads_codes_too():
    assert run("monitor_changes", jurisdiction="US-CO")["status"] != "error"
    assert run("monitor_changes", jurisdiction="DE")["status"] == "error"
