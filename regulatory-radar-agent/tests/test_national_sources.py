"""Official pages for Australia, Canada, Japan, Singapore and the UK.

The dataset had rules for these countries but no regulator page behind them,
so build_evidence_pack and watch_changes refused every call for them, and a
refused call still used up one of the caller's free calls.

NS1  every rule for au, ca, jp, sg and uk is either backed by a registered
     official page or named, with its page, as one Radar cannot read
NS2  a pack for each country with a readable page succeeds with no topics, and
     with each of its advertised topics
NS3  a topic that matches no page is refused with the topics that do match,
     and calling again with any of them works
NS4  excerpts are bounded in characters too: Japanese has no spaces, so 25
     "words" could otherwise be a whole page
NS5  a page that names its charset only in its own head is decoded with it
NS6  results keep the registry order whatever order the pages answer in, one
     failing page never hides another, and one site is read one page at a time
NS7  an answer for a country names its official pages that Radar cannot read;
     such a page is never in the registry
NS9  a country whose every official page refuses our reader (Singapore) is
     refused free, with the pages to open by hand and never a topic to retry
NC4  _paid_preflight answers exactly what the engine answers for a refused
     assess, watch or pack call, without fetching, and stays out of the way of
     every call the engine can attempt
NS8  a diff excerpt always shows what changed: no budget is spent on unchanged
     text, a long line starts near its difference, and new text is always seen
WG5  a paid poll reads pages that no sweep has read yet
WG6  a poll that could read none of its pages and has nothing on record is an
     error, so the payment lane can give the charge back
"""
import email.message
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from src import live_sources  # noqa: E402
from src.core import Jurisdiction, RegulatoryDatabase, RegulatoryRadarCore  # noqa: E402
from src.live_sources import (  # noqa: E402
    EXCERPT_CHAR_LIMIT, OFFICIAL_SOURCES, SourceFetchError, _diff_excerpt,
    collect_source_evidence, fetch_official_source, select_sources, topics_for,
    unread_pages)

NATIONAL = ("au", "ca", "jp", "sg", "uk")
READABLE = ("au", "ca", "jp", "uk")


def site(url):
    """The regulator's site: the host without a leading www."""
    host = urlparse(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def page(source, text=None):
    return {
        "source_id": source.source_id, "title": source.title,
        "authority": source.authority, "jurisdiction": source.jurisdiction,
        "topics": list(source.topics), "source_url": source.url,
        "retrieved_at": "2026-12-29T12:00:00Z",
        "normalizer_version": live_sources.NORMALIZER_VERSION,
        "published_on": source.published_on,
        "normalized_text": text or f"Official text of {source.source_id}",
        "sha256": "0" * 64,
    }


def core(tmp_path, fetcher=page):
    return RegulatoryRadarCore(
        live_fetcher=fetcher, live_fetch_enabled=True,
        snapshot_store_path=str(tmp_path / "snapshots.json"))


def without_clock(answer):
    return {k: v for k, v in answer.items() if k != "timestamp"}


# NS1 -----------------------------------------------------------------------
BACKING = {
    "australia-climate-report-group1": "au-asic-who-must-report",
    "australia-climate-report-group2": "au-asic-who-must-report",
    "australia-climate-report-group3": "au-asic-who-must-report",
    "australia-nger": "au-cer-nger-reporting",
    "canada-ghgrp-2026": "ca-eccc-ghgrp-reporting",
    "canada-osfi-b15": "ca-osfi-b15",
    "canada-csa-climate-disclosure": "ca-bcsc-csa-climate-pause",
    "japan-ssbj-3-trillion": "jp-fsa-ssbj-ordinance",
    "japan-ssbj-1-trillion": "jp-fsa-ssbj-ordinance",
    "japan-ghg-reporting": "jp-moe-ghg-reporting",
    "uk-bng-2023": "uk-defra-biodiversity-net-gain",
    "uk-sdr-2025": "uk-fca-sdr",
    "uk-fca-srs-2027": "uk-fca-climate-reporting",
}
UNREADABLE = {
    "canada-cssb-standards", "japan-gx-ets", "singapore-sgx-climate",
    "singapore-large-nonlisted-climate", "singapore-carbon-tax",
}


def test_ns1_every_national_rule_has_a_page_or_is_named_as_unread():
    rules = {r.id: r for r in RegulatoryDatabase().regulations.values()
             if r.jurisdiction.value in NATIONAL}
    assert set(rules) == set(BACKING) | UNREADABLE
    registered = {s.source_id: s for s in OFFICIAL_SOURCES}
    for rule_id, source_id in BACKING.items():
        assert registered[source_id].jurisdiction == rules[rule_id].jurisdiction.value
    for rule_id in UNREADABLE:
        rule = rules[rule_id]
        assert site(rule.resource_link) in {
            site(p["url"]) for p in unread_pages(rule.jurisdiction.value)}


@pytest.mark.asyncio
async def test_ns7_unread_pages_are_named_and_never_registered(tmp_path):
    hosts = {site(s.url) for s in OFFICIAL_SOURCES}
    assert not hosts & {site(p["url"]) for p in unread_pages("global")}
    radar = core(tmp_path)
    for code in ("ca", "jp"):
        pack = await radar.process(
            {"action": "build_evidence_pack", "jurisdiction": code})
        watch = await radar.process({"action": "watch_changes", "jurisdiction": code})
        assert pack["live_source_monitoring"]["official_pages_not_read"] == unread_pages(code)
        assert watch["official_pages_not_read"] == unread_pages(code)
        assert all(p["reason"] and p["jurisdiction"] == code for p in unread_pages(code))
    us = await radar.process({"action": "build_evidence_pack", "jurisdiction": "us"})
    assert "official_pages_not_read" not in us["live_source_monitoring"]


def test_ns1_registry_entries_are_well_formed():
    ids = [s.source_id for s in OFFICIAL_SOURCES]
    urls = [s.url for s in OFFICIAL_SOURCES]
    assert len(set(ids)) == len(ids) and len(set(urls)) == len(urls)
    for source in OFFICIAL_SOURCES:
        parsed = urlparse(source.url)
        assert parsed.scheme == "https" and not parsed.query, source.source_id
        assert " " not in source.url
        assert not source.url.endswith(".pdf"), "the reader takes text pages"
        assert source.topics == tuple(t.strip().lower() for t in source.topics)
        assert len(set(source.topics)) == len(source.topics)
        for text in (source.title, source.screening_summary, source.review_focus):
            assert text == text.strip() and "  " not in text and "- " not in text


# NS2 / NS3 -----------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("code", READABLE)
async def test_ns2_a_pack_and_a_watch_answer_for_each_country(tmp_path, code):
    radar = core(tmp_path)
    request = {"action": "build_evidence_pack", "jurisdiction": code}
    pack = await radar.process(dict(request))
    assert pack["status"] == "success"
    got = [s["source_id"] for s in pack["live_source_monitoring"]["sources"]]
    assert got == [s.source_id for s in select_sources(code)] and len(got) >= 2
    assert pack["live_source_monitoring"]["status"] == "complete"
    for topic in topics_for(code):
        one = await radar.process({**request, "topics": [topic]})
        assert one["status"] == "success", topic
    watch = await radar.process({"action": "watch_changes", "jurisdiction": code})
    assert watch["status"] == "success"
    assert {s["jurisdiction"] for s in watch["sources_watched"]} == {code}


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["build_evidence_pack", "watch_changes"])
async def test_ns3_an_unmatched_topic_names_the_ones_that_work(tmp_path, action):
    radar = core(tmp_path)
    refused = await radar.process(
        {"action": action, "jurisdiction": "au", "topics": ["biodiversity"]})
    assert refused["status"] == "error" and refused["field"] == "topics"
    assert refused["available_topics"] == topics_for("au")
    assert "nger" in refused["available_topics"]
    again = await radar.process({"action": action, "jurisdiction": "au",
                                 "topics": refused["available_topics"][:1]})
    assert again["status"] == "success"


# NS9 -----------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {"topics": ["climate"]}])
@pytest.mark.parametrize("action", ["build_evidence_pack", "watch_changes"])
async def test_ns9_a_country_with_no_readable_page_names_its_pages(
        tmp_path, action, extra):
    answer = await core(tmp_path, no_fetch).process(
        {"action": action, "jurisdiction": "sg", **extra})
    assert answer["status"] == "error" and answer["field"] == "jurisdiction"
    assert answer["official_pages_not_read"] == unread_pages("sg")
    assert len(answer["official_pages_not_read"]) == 3
    assert "available_topics" not in answer


@pytest.mark.asyncio
async def test_ns9_a_named_page_still_works_whatever_the_country(tmp_path):
    pack = await core(tmp_path).process(
        {"action": "build_evidence_pack", "jurisdiction": "sg",
         "source_ids": ["au-cer-nger-scheme"]})
    assert pack["status"] == "success"


# NS4 -----------------------------------------------------------------------
@pytest.mark.asyncio
async def test_ns4_excerpts_are_bounded_without_spaces(tmp_path):
    before, after = "排出量取引制度" * 400, "温室効果ガス" * 400
    texts = iter([before, after])

    def fetch(source):
        text = next(texts)
        return {**page(source, text), "sha256": str(len(text))}
    request = {"action": "build_evidence_pack", "jurisdiction": "jp",
               "source_ids": ["jp-moe-ghg-reporting"]}
    radar = core(tmp_path, fetch)
    first = await radar.process(dict(request))
    item = first["live_source_monitoring"]["sources"][0]
    assert item["content_excerpt"] == before[:EXCERPT_CHAR_LIMIT]
    second = await radar.process(dict(request))
    item = second["live_source_monitoring"]["sources"][0]
    assert item["change_status"] == "changed"
    body = [l for l in item["diff_excerpt"] if not l.startswith(("---", "+++", "@@", "..."))]
    assert sum(len(l) - 1 for l in body) <= EXCERPT_CHAR_LIMIT
    assert "characters" in item["diff_excerpt"][-1]


def test_ns4_english_excerpts_are_unchanged():
    lines = _diff_excerpt("The rule is open.", " ".join(["word"] * 40))
    assert lines[-1].startswith("... exact diff excerpt limited to 25 source words")
    assert lines[-2] == "+" + " ".join(["word"] * 21)


# NS5 -----------------------------------------------------------------------
class Response:
    status = 200

    def __init__(self, url, body, content_type):
        self.url, self.body = url, body
        self.headers = email.message.Message()
        self.headers["Content-Type"] = content_type

    def geturl(self):
        return self.url

    def read(self, limit=-1):
        return self.body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.mark.parametrize("codec, content_type, meta", [
    ("shift_jis", "text/html", '<meta charset="shift_jis">'),
    ("euc_jp", "text/html",
     '<meta http-equiv="Content-Type" content="text/html; charset=EUC-JP">'),
    ("cp932", "text/html; charset=Shift_JIS", ""),
    ("cp932", "text/html", '<meta charset="x-sjis">'),
    ("utf-8", "text/html; charset=utf-8", '<meta charset="shift_jis">'),
    ("utf-8", "text/html", ""),
    ("utf-8", "text/html", '<meta charset="not-a-codec">'),
])
def test_ns5_the_declared_charset_is_used(monkeypatch, codec, content_type, meta):
    source = next(s for s in OFFICIAL_SOURCES if s.source_id == "jp-moe-ghg-reporting")
    text = "排出量取引制度の届出は九月三十日までに行う。" * 6
    if codec == "cp932":
        text += "第①号 ㈱髙島屋"
    body = f"<html><head>{meta}</head><body><main>{text}</main></body></html>"
    monkeypatch.setattr(live_sources, "urlopen", lambda request, timeout=None:
                        Response(request.full_url, body.encode(codec), content_type))
    assert fetch_official_source(source)["normalized_text"] == text


# NS6 -----------------------------------------------------------------------
def test_ns6_order_isolation_and_one_page_at_a_time_per_site():
    sources = select_sources("global")
    active, overlaps, lock = {}, [], threading.Lock()

    def fetch(source):
        host = urlparse(source.url).hostname
        with lock:
            active[host] = active.get(host, 0) + 1
            if active[host] > 1:
                overlaps.append(host)
        time.sleep(0.02 if source.jurisdiction == "au" else 0.002)
        with lock:
            active[host] -= 1
        if source.source_id == "jp-moe-ghg-reporting":
            raise SourceFetchError("down")
        return page(source)

    evidence, stored, errors = collect_source_evidence(sources, {}, fetcher=fetch)
    expected = [s.source_id for s in sources if s.source_id != "jp-moe-ghg-reporting"]
    assert [e["source_id"] for e in evidence] == expected
    assert [s["source_id"] for s in stored] == expected
    assert [(e["source_id"], e["error_type"]) for e in errors] == [
        ("jp-moe-ghg-reporting", "SourceFetchError")]
    assert overlaps == []


# NC4 -----------------------------------------------------------------------
REFUSED = [
    {"action": "build_evidence_pack"},
    {"action": "build_evidence_pack", "jurisdiction": "atlantis"},
    {"action": "build_evidence_pack", "jurisdiction": "jp", "topics": ["no-such-topic"]},
    {"action": "build_evidence_pack", "jurisdiction": "jp", "topics": "climate"},
    {"action": "build_evidence_pack", "jurisdiction": "jp", "source_ids": ["nope"]},
    {"action": "build_evidence_pack", "jurisdiction": "jp", "lookback_days": 0},
    {"action": "build_evidence_pack", "jurisdiction": "jp",
     "company_profile": {"employee_count": -1}},
    {"action": "watch_changes", "jurisdiction": "uk", "topics": ["no-such-topic"]},
    {"action": "watch_changes", "jurisdiction": "uk", "since": -1},
    {"action": "build_evidence_pack", "jurisdiction": "sg"},
    {"action": "build_evidence_pack", "jurisdiction": "Singapore", "topics": ["climate"]},
    {"action": "watch_changes", "jurisdiction": "sg"},
    {"action": "assess", "jurisdiction": "uk", "sector": "energy"},
    {"action": "assess", "company_name": "Example", "jurisdiction": "uk",
     "sector": "energy", "disclosures": "TCFD"},
    {"action": "assess", "company_name": "Example", "jurisdiction": "uk",
     "sector": "energy", "entity_profile": {1: 2, "zz": 3}},
    {"action": "build_evidence_pack", "jurisdiction": "jp",
     "lookback_days": float("inf")},
    {"action": "monitor_changes", "jurisdiction": "jp", "lookback_days": 0},
    {"action": "monitor_changes", "jurisdiction": "jp", "topics": "climate"},
    {"action": "scan", "jurisdiction": "jp", "query": 5},
    {"action": "assess", "company_name": "Example", "jurisdiction": "uk"},
    {"action": "assess", "company_name": "Example", "jurisdiction": "uk",
     "sector": "alchemy"},
    {"action": "assess", "company_name": "Example", "jurisdiction": "uk",
     "sector": "energy", "annual_revenue_usd": -5},
]
ATTEMPTED = [
    *({"action": "build_evidence_pack", "jurisdiction": code} for code in READABLE),
    {"action": "build_evidence_pack", "jurisdiction": "Germany"},
    {"action": "watch_changes", "jurisdiction": "ca"},
    {"action": "assess", "company_name": "Example", "jurisdiction": "uk",
     "sector": "energy"},
    {"action": "scan", "jurisdiction": "au"},
    {"action": "scan", "jurisdiction": "au", "sector": "Tech", "query": "scope 3"},
    {"action": "monitor_changes", "jurisdiction": "au", "topics": ["anything"]},
    {"action": "describe"},
]


def no_fetch(source):
    raise AssertionError("the preflight must never fetch a page")


@pytest.mark.asyncio
@pytest.mark.parametrize("request_", REFUSED)
async def test_nc4_a_refused_call_is_answered_before_it_is_counted(tmp_path, request_):
    radar = core(tmp_path, no_fetch)
    before = dict(request_)
    early = await radar._paid_preflight(request_)
    assert request_ == before
    assert early is not None and early["status"] == "error"
    engine = await radar.process(dict(request_))
    assert without_clock(early) == without_clock(engine)


@pytest.mark.asyncio
@pytest.mark.parametrize("request_", ATTEMPTED)
async def test_nc4_a_call_the_engine_can_attempt_is_left_alone(tmp_path, request_):
    assert await core(tmp_path, no_fetch)._paid_preflight(request_) is None


@pytest.mark.asyncio
async def test_nc4_a_runtime_without_retrieval_refuses_before_counting():
    radar = RegulatoryRadarCore(live_fetcher=no_fetch, live_fetch_enabled=False)
    early = await radar._paid_preflight(
        {"action": "build_evidence_pack", "jurisdiction": "au"})
    assert early is not None and early["status"] == "error"
    # a watch is left to the paid lane: a caller without a seat is told about
    # the seat, not about this runtime
    assert await radar._paid_preflight(
        {"action": "watch_changes", "jurisdiction": "au"}) is None


# NS3: the topics offered are ones that work with the same source_ids ---------
@pytest.mark.asyncio
async def test_ns3_topic_help_fits_the_source_ids_given(tmp_path):
    radar = core(tmp_path)
    request = {"action": "build_evidence_pack", "jurisdiction": "au",
               "source_ids": ["uk-gov-srs"], "topics": ["cbam"]}
    refused = await radar.process(dict(request))
    assert refused["status"] == "error" and "nger" not in refused["available_topics"]
    for topic in refused["available_topics"]:
        again = await radar.process({**request, "topics": [topic]})
        assert again["status"] == "success", topic


# NS8 -----------------------------------------------------------------------
def quoted(lines):
    return [l for l in lines[2:] if l[:1] in "+-"]


def test_ns8_unchanged_text_is_not_quoted_and_the_change_is():
    same = ["説明" * 100, "概要" * 100]
    lines = _diff_excerpt("\n".join(same + ["期限は七月三十一日"]),
                          "\n".join(same + ["期限は九月三十日"]))
    assert quoted(lines) == ["-期限は七月三十一日", "+期限は九月三十日"]
    english = [" ".join(f"w{i}" for i in range(15)), " ".join(f"v{i}" for i in range(15))]
    lines = _diff_excerpt("\n".join(english + ["Report by 31 July"]),
                          "\n".join(english + ["Report by 30 September"]))
    assert quoted(lines) == ["-Report by 31 July", "+Report by 30 September"]


def test_ns8_a_change_deep_in_a_long_line_is_shown():
    lines = _diff_excerpt("制度の説明" * 200 + "期限は七月", "制度の説明" * 200 + "期限は九月")
    old, new = quoted(lines)
    assert old.endswith("期限は七月") and new.endswith("期限は九月")
    long = " ".join(f"w{i}" for i in range(80))
    old, new = quoted(_diff_excerpt(long + " due 31 July", long + " due 30 September"))
    assert old.endswith("due 31 July") and new.endswith("due 30 September")


def test_ns8_long_removed_text_never_hides_the_new_text():
    lines = _diff_excerpt("\n".join("旧" * 400 for _ in range(3)), "新しい期限")
    assert "+新しい期限" in lines and "limited" in lines[-1]


def test_ns8_text_that_looks_like_a_diff_header_is_bounded_too():
    for before, after in (("-- " + "a" * 5000, "x"), ("x", "++ " + "b" * 5000)):
        body = quoted(_diff_excerpt(before, after))
        assert sum(len(l) - 1 for l in body) <= EXCERPT_CHAR_LIMIT


# WG5 / WG6 -----------------------------------------------------------------
@pytest.mark.asyncio
async def test_wg5_a_new_countrys_first_poll_reads_its_pages(tmp_path, monkeypatch):
    import src.core as core_module
    every = OFFICIAL_SOURCES
    earlier = tuple(s for s in every if s.jurisdiction not in NATIONAL)
    radar = core(tmp_path)
    for module in (live_sources, core_module):
        monkeypatch.setattr(module, "OFFICIAL_SOURCES", earlier)
    assert (await radar.sweep_sources())["sources_checked"] == len(earlier)
    for module in (live_sources, core_module):
        monkeypatch.setattr(module, "OFFICIAL_SOURCES", every)
    first = await radar.process({"action": "watch_changes", "jurisdiction": "au"})
    assert first["watch_status"] == "complete" and first["swept_for_this_call"]
    assert first["changes"] == [] and len(first["baseline_only"]) == 3
    second = await radar.process({"action": "watch_changes", "jurisdiction": "jp"})
    assert second["swept_for_this_call"] is False


@pytest.mark.asyncio
async def test_wg6_a_poll_that_read_nothing_is_an_error(tmp_path):
    down = {"au"}

    def fetch(source):
        if source.jurisdiction in down:
            raise SourceFetchError("down")
        return page(source)
    radar = core(tmp_path, fetch)
    request = {"action": "watch_changes", "jurisdiction": "au"}
    answer = await radar.process(dict(request))
    assert answer["status"] == "error" and answer["error_type"] == "BackendError"
    assert len(answer["could_not_check"]) == 3 and "changes" not in answer
    # a failing page is retried by the next due sweep, not by every poll
    again = await radar.process(dict(request))
    assert again["last_sweep_at"] == answer["last_sweep_at"]
    uk = await radar.process({**request, "jurisdiction": "uk"})
    assert uk["status"] == "success" and uk["watch_status"] == "complete"
