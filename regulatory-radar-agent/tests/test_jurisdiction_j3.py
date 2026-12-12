"""J3: jurisdiction text that names one covered jurisdiction is read; text
that names several, or an uncovered place, is refused with a clear reason.

I1  every spelling accepted before J3 reads exactly as before
I2  lossless spellings (dotted, "the ...", "State of ...", EU-27, ISO-3,
    "US federal") read as their jurisdiction
I3  a place with its qualifier reads as the place only when the parts agree
I4  text naming two different jurisdictions is refused, naming each one
I5  uncovered or ambiguous places are still refused, never guessed
I6  the free-call preflight and the engine agree on every case
"""
import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from src import core  # noqa: E402
from src.validation import (  # noqa: E402
    JURISDICTION_ALIASES, JURISDICTION_WITHIN, VALID_JURISDICTIONS,
    normalize_jurisdiction,
)

ENGINE = core.RegulatoryRadarCore()


def run(action="scan", **request):
    return asyncio.run(ENGINE.process({"action": action, **request}))


def ids(response):
    regs = response.get("regulations") or (response.get("data") or {}).get("regulations") or []
    return [r.get("id") or r.get("name") for r in regs]


def test_i1_every_pre_j3_spelling_reads_as_before():
    for given in list(VALID_JURISDICTIONS) + list(JURISDICTION_ALIASES):
        expected = JURISDICTION_ALIASES.get(given, given)
        expected = JURISDICTION_WITHIN.get(expected, expected)
        assert normalize_jurisdiction(given) == expected, given
    for place, parent in JURISDICTION_WITHIN.items():
        assert normalize_jurisdiction(place) == parent
    assert normalize_jurisdiction("ca") == "ca"          # Canada stays Canada


@pytest.mark.parametrize("given,canonical", [
    ("U.K.", "uk"), ("u.s.", "us"), ("E.U.", "eu"), ("the EU", "eu"),
    ("The United States", "us"), ("State of California", "california"),
    ("EU-27", "eu"), ("EU27", "eu"), ("US federal", "us"), ("GBR", "uk"),
    ("JPN", "jp"),
])
def test_i2_lossless_spellings(given, canonical):
    assert normalize_jurisdiction(given) == canonical
    got = run(jurisdiction=given)
    assert got["status"] != "error"
    assert ids(got) == ids(run(jurisdiction=canonical))


@pytest.mark.parametrize("given,canonical,read_as", [
    ("California, USA", "california", None),
    ("CA, USA", "california", None),
    ("CA (California)", "california", None),
    ("United States - California", "california", None),
    ("california (us)", "california", None),
    ("Texas, US", "us", "us"),
    ("Germany (EU)", "eu", "eu"),
    ("UK / United Kingdom", "uk", None),
])
def test_i3_place_with_its_qualifier(given, canonical, read_as):
    assert normalize_jurisdiction(given) == canonical
    got = run(jurisdiction=given)
    assert got["status"] != "error"
    assert ids(got) == ids(run(jurisdiction=canonical))
    reading = got.get("input_read_as")
    assert (reading["jurisdiction"]["read_as"] if reading else None) == read_as


@pytest.mark.parametrize("given,named", [
    ("US, EU", ["us", "eu"]), ("UK & EU", ["uk", "eu"]),
    ("US/EU", ["us", "eu"]), ("EU and UK", ["eu", "uk"]),
    ("CA, US, EU", ["ca", "us", "eu"]),
])
def test_i4_several_jurisdictions_are_refused_by_name(given, named):
    got = run(jurisdiction=given)
    assert got["status"] == "error" and got.get("first_call_help")
    assert f"one jurisdiction per call: call once for each of {named}" in got["message"]


@pytest.mark.parametrize("given", [
    "Ontario", "Georgia", "Georgia, USA", "Paris, France", "Brazil",
    "Trinidad and Tobago", "US-TX", "the", "",
])
def test_i5_uncovered_or_ambiguous_places_are_refused(given):
    got = run(jurisdiction=given)
    assert got["status"] == "error"


@pytest.mark.parametrize("given", [
    "California, USA", "U.K.", "EU-27", "US, EU", "Ontario", "Texas, US",
])
def test_i6_preflight_and_engine_agree(given):
    readable = core._readable_scope({"action": "scan", "jurisdiction": given})
    assert readable == (run(jurisdiction=given)["status"] != "error")


def test_assess_and_monitor_read_the_same_way():
    assert run("monitor_changes", jurisdiction="California, USA")["status"] != "error"
    got = run("monitor_changes", jurisdiction="US, EU")
    assert got["status"] == "error" and "one jurisdiction per call" in got["message"]


@pytest.mark.parametrize("given,named", [
    ("Canada, United States", ["ca", "us"]), ("CAN, USA", ["ca", "us"]),
    ("Canada (California)", ["ca", "california"]),
])
def test_j3a_canada_named_explicitly_is_never_read_as_california(given, named):
    assert normalize_jurisdiction(given) != "california"
    got = run(jurisdiction=given)
    assert got["status"] == "error"
    assert f"one jurisdiction per call: call once for each of {named}" in got["message"]
