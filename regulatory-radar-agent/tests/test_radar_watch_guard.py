"""Radar Watch guard: a subscriber never misses a change and never reads an
unchecked page as "no change".

WG1  a cursor past the end of the log (the log was rebuilt) is reported as
     cursor_reset and every logged change for the selection is returned
WG2  the cursor counts every log line, so the answer ties it to a selection
     (cursor_scope) and next_poll repeats that selection
WG3  next_poll repeats every setting of the poll, max_age_hours included, so
     following it never falls back to the 24 hour default
WG4  a source is "checked" only when the last sweep actually retrieved it;
     otherwise it is could_not_check with a reason, the watch is partial, and
     coverage_note's empty-list promise excludes it by name
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent), str(Path(__file__).resolve().parent)]

from src.core import RegulatoryRadarCore  # noqa: E402
from src import live_sources  # noqa: E402
from src.live_sources import change_log_path, load_change_log  # noqa: E402
from test_radar_watch import (  # noqa: E402
    ALL, BASE, CARB, SEC, Pages, age_last_sweep, poll)


@pytest.fixture()
def radar(tmp_path):
    pages = Pages()
    store = tmp_path / "radar" / "snapshots.json"
    core = RegulatoryRadarCore(live_fetcher=pages, live_fetch_enabled=True,
                               snapshot_store_path=str(store))
    return core, pages, store


async def follow(core, answer):
    """Poll exactly as the previous answer's next_poll says."""
    assert answer["next_poll"]["tool"] == "watch_changes"
    return await poll(core, **answer["next_poll"]["arguments"])


# ---------------------------------------------------------------- WG1
@pytest.mark.asyncio
async def test_wg1_cursor_past_a_rebuilt_log_returns_every_change(radar):
    core, pages, store = radar
    first = await poll(core, jurisdiction="us")
    # a long-lived subscriber holds a high cursor
    stale_cursor = first["cursor"] + 50
    # the log is rebuilt (store moved / droplet rebuilt) and a change lands
    change_log_path(store).unlink()
    await poll(core, jurisdiction="us")                    # fresh baseline sweep
    pages.text[SEC] = BASE + "The Commission adopted a final amendment."
    age_last_sweep(store, 30)
    got = await poll(core, jurisdiction="us", since=stale_cursor)
    assert got["cursor_reset"] is True
    assert [c["source_id"] for c in got["changes"]] == [SEC]
    assert got["cursor"] == load_change_log(store)[-1]["seq"] < stale_cursor
    assert "rebuilt" in got["coverage_note"]
    # from the returned cursor the subscriber is back in step
    again = await follow(core, got)
    assert again["cursor_reset"] is False and again["changes"] == []


@pytest.mark.asyncio
async def test_wg1_normal_cursor_is_not_a_reset_and_never_goes_back(radar):
    core, pages, store = radar
    answer = await poll(core, jurisdiction="california")
    for step in range(3):
        pages.text[CARB] = BASE + f"Revision {step} of the reporting guidance."
        age_last_sweep(store, 30)
        nxt = await follow(core, answer)
        assert nxt["cursor_reset"] is False
        assert nxt["cursor"] >= answer["cursor"]
        assert [c["source_id"] for c in nxt["changes"]] == [CARB]
        assert all(c["seq"] > answer["cursor"] for c in nxt["changes"])
        answer = nxt


@pytest.mark.asyncio
async def test_wg1_following_next_poll_sees_every_change_exactly_once(radar):
    """Changes landing between polls, from sweeps and from evidence packs,
    each reach a subscriber that only ever follows next_poll."""
    core, pages, store = radar
    answer = await poll(core, jurisdiction="us", max_age_hours=6)
    seen = []
    script = [("sweep", SEC, "Rule text revised in section two."),
              ("pack", SEC, "Comment period extended to September."),
              ("sweep", CARB, "Guidance posted for first reporting year."),
              ("sweep", None, None)]
    for kind, source_id, text in script:
        if source_id:
            pages.text[source_id] = BASE + text
        if kind == "pack":
            await core.process({"action": "build_evidence_pack",
                                "jurisdiction": "us", "source_ids": [source_id]})
        else:
            age_last_sweep(store, 7)
        answer = await follow(core, answer)
        seen += [c["event_id"] for c in answer["changes"]]
    logged = [r["event_id"] for r in load_change_log(store)
              if r["type"] == "change"]
    assert seen == logged and len(logged) == 3


# ---------------------------------------------------------------- WG2
@pytest.mark.asyncio
async def test_wg2_cursor_is_tied_to_the_selection(radar):
    core, _pages, _store = radar
    got = await poll(core, jurisdiction="eu", topics=["CSRD"])
    assert got["cursor_scope"] == {"jurisdiction": "eu", "topics": ["CSRD"]}
    args = got["next_poll"]["arguments"]
    assert (args["jurisdiction"], args["topics"]) == ("eu", ["CSRD"])
    assert "same jurisdiction and topics" in got["coverage_note"]


# ---------------------------------------------------------------- WG3
@pytest.mark.asyncio
@pytest.mark.parametrize("hours", [1, 6, 24, 168])
async def test_wg3_next_poll_keeps_max_age_hours(radar, hours):
    core, _pages, _store = radar
    got = await poll(core, jurisdiction="us", max_age_hours=hours)
    assert got["next_poll"]["arguments"]["max_age_hours"] == hours


@pytest.mark.asyncio
async def test_wg3_following_next_poll_keeps_the_custom_freshness(radar):
    core, pages, store = radar
    first = await poll(core, jurisdiction="us", max_age_hours=2)
    age_last_sweep(store, 3)                  # stale for 2h, fresh for 24h
    pages.fetches.clear()
    second = await follow(core, first)
    assert second["swept_for_this_call"] is True
    assert sorted(pages.fetches) == ALL


@pytest.mark.asyncio
async def test_wg3_next_poll_arguments_pass_the_mcp_validator(radar):
    from src.validation import validate_watch_changes_input
    core, _pages, _store = radar
    got = await poll(core, jurisdiction="california", max_age_hours=12)
    validated = validate_watch_changes_input(got["next_poll"]["arguments"])
    assert validated["max_age_hours"] == 12 and validated["since"] == got["cursor"]


# ---------------------------------------------------------------- WG4
@pytest.mark.asyncio
async def test_wg4_failed_page_is_could_not_check_with_a_reason(radar):
    core, pages, _store = radar
    pages.fail.add(CARB)
    got = await poll(core, jurisdiction="california")
    assert got["watch_status"] == "partial"
    by_id = {s["source_id"]: s for s in got["sources_watched"]}
    assert by_id[CARB]["check_status"] == "could_not_check"
    assert "could not be retrieved" in by_id[CARB]["could_not_check_reason"]
    assert "SourceFetchError" in by_id[CARB]["could_not_check_reason"]
    assert got["could_not_check"] == [
        {"source_id": CARB, "reason": by_id[CARB]["could_not_check_reason"]}]
    assert CARB in got["coverage_note"] and "not checked" in got["coverage_note"]
    assert "unreachable" not in json.dumps(got["could_not_check"])  # no error text


@pytest.mark.asyncio
async def test_wg4_page_added_after_the_last_sweep_is_not_called_checked(
        radar, monkeypatch):
    core, pages, store = radar
    newcomer = "epa-ghgrp-rulemaking"
    registered = list(live_sources.OFFICIAL_SOURCES)
    without = [s for s in registered if s.source_id != newcomer]
    import src.core as core_module
    monkeypatch.setattr(live_sources, "OFFICIAL_SOURCES", without)
    monkeypatch.setattr(core_module, "OFFICIAL_SOURCES", without)
    await poll(core, jurisdiction="us")            # sweep without the new page
    monkeypatch.setattr(live_sources, "OFFICIAL_SOURCES", registered)
    monkeypatch.setattr(core_module, "OFFICIAL_SOURCES", registered)
    got = await poll(core, jurisdiction="us")      # sweep still fresh: no fetch
    by_id = {s["source_id"]: s for s in got["sources_watched"]}
    assert by_id[newcomer]["check_status"] == "could_not_check"
    assert by_id[newcomer]["retrieved_in_last_sweep"] is False
    assert "added to the watch after the last sweep" in \
        by_id[newcomer]["could_not_check_reason"]
    assert got["watch_status"] == "partial"
    # once a sweep retrieves it, it is a first retrieval, then checked
    age_last_sweep(store, 30)
    later = await poll(core, jurisdiction="us")
    entry = {s["source_id"]: s for s in later["sources_watched"]}[newcomer]
    assert entry["check_status"] == "baseline_only"
    assert later["baseline_only"] == [newcomer]
    assert later["watch_status"] == "complete"
    age_last_sweep(store, 30)
    last = await poll(core, jurisdiction="us")
    assert {s["source_id"]: s for s in last["sources_watched"]}[newcomer][
        "check_status"] == "checked"


@pytest.mark.asyncio
async def test_wg4_change_on_a_failed_page_is_reported_when_it_comes_back(radar):
    core, pages, store = radar
    first = await poll(core, jurisdiction="california")
    pages.fail.add(CARB)
    pages.text[CARB] = BASE + "The board delayed the first reporting date."
    age_last_sweep(store, 30)
    missed = await follow(core, first)
    assert missed["changes"] == [] and missed["watch_status"] == "partial"
    pages.fail.clear()
    age_last_sweep(store, 30)
    back = await follow(core, missed)
    assert [c["source_id"] for c in back["changes"]] == [CARB]
    assert back["watch_status"] == "complete" and back["could_not_check"] == []


@pytest.mark.asyncio
async def test_wg4_sweep_line_names_checked_baseline_and_failure_class(radar):
    core, pages, store = radar
    pages.fail.add(SEC)
    await poll(core, jurisdiction="us")
    sweep = [r for r in load_change_log(store) if r["type"] == "sweep"][-1]
    assert SEC not in sweep["checked_source_ids"]
    assert sorted(sweep["checked_source_ids"] + [SEC]) == ALL
    assert sweep["baseline_source_ids"] == sweep["checked_source_ids"]
    assert sweep["failure_types"] == {SEC: "SourceFetchError"}


@pytest.mark.asyncio
async def test_wg4_legacy_sweep_line_without_checked_ids_still_reads(radar):
    """A log written before this release has no checked_source_ids."""
    core, pages, store = radar
    await poll(core, jurisdiction="us")
    path = change_log_path(store)
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    for record in lines:
        for key in ("checked_source_ids", "baseline_source_ids", "failure_types"):
            record.pop(key, None)
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in lines))
    got = await poll(core, jurisdiction="us")
    assert got["watch_status"] == "complete"
    assert {s["check_status"] for s in got["sources_watched"]} == {"checked"}


@pytest.mark.asyncio
async def test_wg4_public_status_uses_the_same_coverage(radar):
    core, pages, _store = radar
    pages.fail.add(SEC)
    await poll(core, jurisdiction="us")
    by_id = {s["source_id"]: s for s in core.watch_status()["sources"]}
    assert by_id[SEC]["check_status"] == "could_not_check"
    assert by_id[SEC]["retrieved_in_last_sweep"] is False
    assert by_id[CARB]["retrieved_in_last_sweep"] is True


# ------------------------------------------------- no price or gate change
def test_watch_tool_signature_and_seat_text_unchanged():
    text = (ROOT / "adapters" / "mcp_server.py").read_text()
    assert "async def watch_changes(jurisdiction: Optional[str] = None," in text
    assert "$19 Starter" in text and "$0.25 over x402" in text
