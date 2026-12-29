"""Radar Watch covers four official U.S. EPA pages for energy companies.

The paid watch had one U.S. federal page (the SEC climate rule), so a U.S.
energy company watching for change heard nothing about the EPA programs that
move its deadlines most: greenhouse-gas reporting, the oil and gas methane
rules, the power plant carbon standards and the methane super emitter
program. These tests pin those four pages and show the watch reports a new
notice on them.

EP1  the registry holds the four EPA pages, each served over https from
     www.epa.gov, in the us jurisdiction, under the energy and emissions topics
EP2  a us watch filtered to energy watches exactly the four EPA pages; a
     california watch (which includes us pages) watches them too; an eu or
     global-by-topic watch for cbam does not
EP3  through the real fetch and normalizer, the first sweep is a baseline and a
     new notice on the GHGRP page is reported as exactly one change for
     epa-ghgrp-rulemaking, with the new notice in the diff excerpt
EP4  a change to the page's header, script data or footer alone is not a change
EP5  a redirect away from www.epa.gov fails closed
EP6  every source registered before these four is unchanged and keeps its place
"""
import email.message
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from src.core import RegulatoryRadarCore  # noqa: E402
from src import live_sources  # noqa: E402
from src.live_sources import (  # noqa: E402
    OFFICIAL_SOURCES, SourceFetchError, change_log_path, fetch_official_source,
    load_change_log, select_sources)

FIXTURES = ROOT / "tests" / "fixtures"
BEFORE = (FIXTURES / "us_epa_ghgrp_notices_before.html").read_text(encoding="utf-8")
AFTER = (FIXTURES / "us_epa_ghgrp_notices_after.html").read_text(encoding="utf-8")

GHGRP = "epa-ghgrp-rulemaking"
GHGRP_URL = "https://www.epa.gov/ghgreporting/rulemaking-notices-ghg-reporting"
EPA_SOURCES = {
    GHGRP: GHGRP_URL,
    "epa-oil-gas-air-rules": (
        "https://www.epa.gov/controlling-air-pollution-oil-and-natural-gas-"
        "industry/actions-and-notices-about-oil-and-natural-gas"),
    "epa-power-plant-ghg-standards": (
        "https://www.epa.gov/stationary-sources-air-pollution/"
        "greenhouse-gas-standards-and-guidelines-fossil-fuel-fired-power"),
    "epa-methane-super-emitter": (
        "https://www.epa.gov/compliance/methane-super-emitter-program"),
}

# The registry as it stood before the EPA pages were added, in order.
EARLIER_SOURCES = [
    "sec-climate-disclosure-2026",
    "eu-csrd-delegated-acts",
    "eu-esrs-revision-2026",
    "carb-corporate-climate-program",
    "carb-climate-disclosure-rulemaking",
    "carb-climate-disclosure-resources",
    "eu-cbam-news",
]


class FakeResponse:
    def __init__(self, url, body, final_url=None):
        self._url = final_url or url
        self._body = body.encode("utf-8")
        self.status = 200
        self.headers = email.message.Message()
        self.headers["Content-Type"] = "text/html; charset=utf-8"

    def geturl(self):
        return self._url

    def read(self, limit=-1):
        return self._body if limit < 0 else self._body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Web:
    """Stands in for urlopen: serves the GHGRP page from a fixture and a plain
    official notice for every other source."""

    def __init__(self):
        self.pages = {source.url: (
            "<html><body><main>Official notice. The program applies to "
            "covered facilities and the agency has published guidance for "
            f"the next reporting year. {source.source_id}"
            "</main></body></html>") for source in OFFICIAL_SOURCES}
        self.pages[GHGRP_URL] = BEFORE
        self.redirect = {}

    def __call__(self, request, timeout=None):
        url = request.full_url
        return FakeResponse(url, self.pages[url], self.redirect.get(url))


@pytest.fixture()
def web(monkeypatch):
    fake = Web()
    monkeypatch.setattr(live_sources, "urlopen", fake)
    return fake


@pytest.fixture()
def radar(tmp_path, web):
    store = tmp_path / "radar" / "snapshots.json"
    core = RegulatoryRadarCore(live_fetch_enabled=True,
                               snapshot_store_path=str(store))
    return core, web, store


def source(source_id):
    return next(s for s in OFFICIAL_SOURCES if s.source_id == source_id)


def age_last_sweep(store, hours):
    path = change_log_path(store)
    lines = path.read_text().splitlines()
    for index in range(len(lines) - 1, -1, -1):
        record = json.loads(lines[index])
        if record["type"] == "sweep":
            record["at"] = (datetime.utcnow() - timedelta(hours=hours)
                            ).isoformat() + "Z"
            lines[index] = json.dumps(record, sort_keys=True)
            break
    path.write_text("\n".join(lines) + "\n")


async def poll(core, **request):
    return await core.process({"action": "watch_changes", **request})


def test_ep1_registry_holds_the_four_epa_pages():
    for source_id, url in EPA_SOURCES.items():
        entry = source(source_id)
        parsed = urlparse(entry.url)
        assert entry.url == url
        assert parsed.scheme == "https"
        assert parsed.hostname == "www.epa.gov"
        assert entry.authority == "U.S. Environmental Protection Agency"
        assert entry.jurisdiction == "us"
        assert {"energy", "emissions"} <= set(entry.topics)
        assert entry.screening_summary and entry.review_focus


def test_ep2_energy_watch_selects_exactly_the_epa_pages():
    us_energy = [s.source_id for s in select_sources("us", ["energy"])]
    assert us_energy == sorted(EPA_SOURCES)
    california = {s.source_id for s in select_sources("california")}
    assert set(EPA_SOURCES) <= california
    assert not set(EPA_SOURCES) & {s.source_id for s in select_sources("eu")}
    assert [s.source_id for s in select_sources("us", ["methane"])] == [
        "epa-methane-super-emitter", "epa-oil-gas-air-rules"]
    assert [s.source_id for s in select_sources("us", ["power-plants"])] == [
        "epa-power-plant-ghg-standards"]


@pytest.mark.asyncio
async def test_ep3_a_new_ghgrp_notice_is_reported_once(radar):
    core, web, store = radar
    first = await poll(core, jurisdiction="us", topics=["energy"])
    assert first["status"] == "success" and first["changes"] == []
    assert sorted(w["source_id"] for w in first["sources_watched"]) == sorted(
        EPA_SOURCES)
    assert first["sources_not_retrieved_in_last_sweep"] == []

    web.pages[GHGRP_URL] = AFTER
    age_last_sweep(store, 30)
    second = await poll(core, jurisdiction="us", topics=["energy"],
                        since=first["cursor"])
    assert second["change_count"] == 1
    change = second["changes"][0]
    assert change["source_id"] == GHGRP
    assert change["source_url"] == GHGRP_URL
    added = " ".join(line for line in change["diff_excerpt"]
                     if line.startswith("+") and not line.startswith("+++"))
    assert "Proposed Rule (test notice)" in added
    assert change["previous_sha256"] != change["sha256"]

    age_last_sweep(store, 30)
    third = await poll(core, jurisdiction="us", topics=["energy"],
                       since=second["cursor"])
    assert third["changes"] == []
    logged = [r for r in load_change_log(store)
              if r["type"] == "change" and r["source_id"] == GHGRP]
    assert len(logged) == 1


@pytest.mark.asyncio
async def test_ep3_a_plain_us_watch_also_reports_it(radar):
    core, web, store = radar
    first = await poll(core, jurisdiction="us")
    watched = {w["source_id"] for w in first["sources_watched"]}
    assert set(EPA_SOURCES) <= watched
    assert "sec-climate-disclosure-2026" in watched
    web.pages[GHGRP_URL] = AFTER
    age_last_sweep(store, 30)
    second = await poll(core, jurisdiction="us", since=first["cursor"])
    assert [c["source_id"] for c in second["changes"]] == [GHGRP]


@pytest.mark.asyncio
async def test_ep4_page_chrome_alone_is_not_a_change(radar):
    core, web, store = radar
    first = await poll(core, jurisdiction="us", topics=["ghgrp"])
    web.pages[GHGRP_URL] = (BEFORE
        .replace("Report a Violation.", "Report a Violation. Newsroom.")
        .replace("Last updated on December 1, 2026.",
                 "Last updated on December 14, 2026.")
        .replace('"page": "ghgreporting"', '"page": "ghgreporting-v2"'))
    assert web.pages[GHGRP_URL] != BEFORE
    age_last_sweep(store, 30)
    second = await poll(core, jurisdiction="us", topics=["ghgrp"],
                        since=first["cursor"])
    assert second["changes"] == []


@pytest.mark.parametrize("source_id", sorted(EPA_SOURCES))
def test_ep5_redirect_off_epa_fails_closed(web, source_id):
    web.redirect[EPA_SOURCES[source_id]] = "https://example.com/epa-notice"
    with pytest.raises(SourceFetchError):
        fetch_official_source(source(source_id))


def test_ep6_earlier_sources_are_unchanged_and_in_place():
    ids = [s.source_id for s in OFFICIAL_SOURCES]
    assert ids[:len(EARLIER_SOURCES)] == EARLIER_SOURCES
    # later pages are only ever appended
    assert ids[len(EARLIER_SOURCES):len(EARLIER_SOURCES) + 4] == [
        "epa-ghgrp-rulemaking", "epa-oil-gas-air-rules",
        "epa-power-plant-ghg-standards", "epa-methane-super-emitter"]
