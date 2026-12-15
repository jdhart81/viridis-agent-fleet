"""Authoritative-source monitoring for Regulatory Radar.

The source registry is code-owned. Callers cannot supply arbitrary URLs, which
keeps the network boundary auditable and prevents the evidence-pack surface
from becoming an SSRF proxy. Snapshot persistence is optional and journaled.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from difflib import unified_diff
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Callable, Iterable
from urllib.parse import urlparse
from urllib.request import Request, urlopen


PACK_SCHEMA = "viridis-regulatory-change-evidence-pack-v1"
SNAPSHOT_SCHEMA = "viridis-regulatory-source-snapshots-v1"
JOURNAL_SCHEMA = "viridis-regulatory-source-journal-v1"
NORMALIZER_VERSION = "visible-text-v2"
MAX_RESPONSE_BYTES = 2_000_000
DEFAULT_TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class OfficialSource:
    source_id: str
    title: str
    authority: str
    jurisdiction: str
    topics: tuple[str, ...]
    url: str
    published_on: str | None
    screening_summary: str
    review_focus: str


OFFICIAL_SOURCES: tuple[OfficialSource, ...] = (
    OfficialSource(
        source_id="sec-climate-disclosure-2026",
        title="SEC proposal to rescind climate-related disclosure rules",
        authority="U.S. Securities and Exchange Commission",
        jurisdiction="us",
        topics=("climate", "disclosure", "sec", "reporting"),
        url=(
            "https://www.sec.gov/newsroom/press-releases/"
            "2026-49-sec-proposes-rescission-climate-related-disclosure-rules"
        ),
        published_on="2026-05-29",
        screening_summary=(
            "The SEC proposed rescinding its 2024 climate-disclosure rules. "
            "Existing securities-law materiality obligations and state-level "
            "requirements may still need separate review."
        ),
        review_focus=(
            "Track proposal status and effective dates; separately assess "
            "materiality-based and state disclosure duties."
        ),
    ),
    OfficialSource(
        source_id="eu-csrd-delegated-acts",
        title="Corporate Sustainability Reporting Directive delegated acts",
        authority="European Commission",
        jurisdiction="eu",
        topics=("csrd", "esrs", "disclosure", "reporting"),
        url=(
            "https://finance.ec.europa.eu/regulation-and-supervision/"
            "financial-services-legislation/implementing-and-delegated-acts/"
            "corporate-sustainability-reporting-directive_en"
        ),
        published_on=None,
        screening_summary=(
            "The Commission page centralizes delegated acts under the CSRD. "
            "It is monitored for revised standards, amendments, corrigenda, "
            "and adoption-status changes."
        ),
        review_focus=(
            "Confirm the controlling delegated act, scrutiny status, effective "
            "date, and entity-specific scope before implementation."
        ),
    ),
    OfficialSource(
        source_id="eu-esrs-revision-2026",
        title="European Commission revised sustainability reporting standards",
        authority="European Commission",
        jurisdiction="eu",
        topics=("csrd", "esrs", "disclosure", "reporting"),
        url=(
            "https://finance.ec.europa.eu/news/"
            "commission-adopts-revised-sustainability-reporting-standards-"
            "reduce-administrative-burdens-eu-2026-07-03_en"
        ),
        published_on="2026-07-03",
        screening_summary=(
            "The Commission says it adopted shorter revised ESRS and a "
            "voluntary standard for smaller companies, with mandatory "
            "datapoints reduced by more than 60 percent."
        ),
        review_focus=(
            "Reconfirm CSRD scope, map the current materiality and data "
            "inventory to the revised datapoints, and verify legal timing."
        ),
    ),
    OfficialSource(
        source_id="carb-corporate-climate-program",
        title="California corporate climate reporting program",
        authority="California Air Resources Board",
        jurisdiction="california",
        topics=("sb253", "sb261", "emissions", "climate", "reporting"),
        url=(
            "https://ww2.arb.ca.gov/our-work/programs/"
            "california-corporate-greenhouse-gas-reporting-and-climate-"
            "related-financial-risk"
        ),
        published_on=None,
        screening_summary=(
            "CARB's program page tracks SB 253 and SB 261 implementation, "
            "including rulemaking, fees, reporting milestones, and enforcement "
            "resources."
        ),
        review_focus=(
            "Verify the current effective date and reporting calendar, covered-"
            "entity thresholds, fees, assurance requirements, litigation, and "
            "enforcement posture."
        ),
    ),
    OfficialSource(
        source_id="carb-climate-disclosure-rulemaking",
        title="California corporate climate disclosure initial rulemaking",
        authority="California Air Resources Board",
        jurisdiction="california",
        topics=("sb253", "sb261", "emissions", "climate", "reporting"),
        url=(
            "https://ww2.arb.ca.gov/rulemaking/2025/"
            "california-corporate-greenhouse-gas-reporting-and-climate-"
            "related-financial-risk"
        ),
        published_on=None,
        screening_summary=(
            "CARB's rulemaking page publishes the initial regulation record, "
            "final package, OAL submission status, and controlling materials."
        ),
        review_focus=(
            "Verify OAL determination and effective date, the final regulation "
            "order, first-year reporting deadline, and fee definitions."
        ),
    ),
    OfficialSource(
        source_id="carb-climate-disclosure-resources",
        title="California corporate climate disclosure resources",
        authority="California Air Resources Board",
        jurisdiction="california",
        topics=("sb253", "sb261", "emissions", "climate", "reporting"),
        url=(
            "https://ww2.arb.ca.gov/our-work/programs/"
            "corporate-ghg-reporting/resources"
        ),
        published_on=None,
        screening_summary=(
            "CARB's resources page publishes FAQs, covered-entity lists, "
            "reporting templates, enforcement notices, and docket links."
        ),
        review_focus=(
            "Check the dates and versions of FAQs, entity lists, templates, "
            "enforcement guidance, and the SB 261 docket status."
        ),
    ),
    OfficialSource(
        source_id="eu-cbam-news",
        title="Carbon Border Adjustment Mechanism communication and news",
        authority="European Commission",
        jurisdiction="eu",
        topics=("cbam", "customs", "carbon-border", "emissions", "trade",
                "climate"),
        url=(
            "https://taxation-customs.ec.europa.eu/"
            "carbon-border-adjustment-mechanism/cbam-communication-and-news_en"
        ),
        published_on=None,
        screening_summary=(
            "The Taxation and Customs Union page lists the Commission's CBAM "
            "announcements: scope extensions, declarant and verifier "
            "procedures, certificate prices, guidance, and registry changes."
        ),
        review_focus=(
            "Open the new announcement, confirm the legal act and the date it "
            "applies from, and check which imports, declarants, and customs "
            "territories it covers."
        ),
    ),
    OfficialSource(
        source_id="epa-ghgrp-rulemaking",
        title="Greenhouse Gas Reporting Program rulemaking notices",
        authority="U.S. Environmental Protection Agency",
        jurisdiction="us",
        topics=("ghgrp", "greenhouse-gas", "reporting", "emissions",
                "energy", "oil-gas", "climate"),
        url="https://www.epa.gov/ghgreporting/rulemaking-notices-ghg-reporting",
        published_on=None,
        screening_summary=(
            "EPA lists every proposed, interim and final rule for the "
            "Greenhouse Gas Reporting Program (40 CFR Part 98), including "
            "reporting-year deadline extensions and changes to the petroleum "
            "and natural gas subpart W."
        ),
        review_focus=(
            "Open the new notice, confirm whether it is proposed, interim or "
            "final, which subparts and reporting years it touches, and any "
            "new submission deadline or comment period."
        ),
    ),
    OfficialSource(
        source_id="epa-oil-gas-air-rules",
        title="Actions and notices about oil and natural gas air rules",
        authority="U.S. Environmental Protection Agency",
        jurisdiction="us",
        topics=("oil-gas", "methane", "energy", "emissions", "air",
                "climate"),
        url=(
            "https://www.epa.gov/controlling-air-pollution-oil-and-natural-"
            "gas-industry/actions-and-notices-about-oil-and-natural-gas"
        ),
        published_on=None,
        screening_summary=(
            "EPA's page for the oil and natural gas methane and VOC standards "
            "(NSPS OOOOb and emission guidelines OOOOc) lists proposals, "
            "reconsiderations, final rules and compliance-date changes."
        ),
        review_focus=(
            "Open the new action, confirm its Federal Register status, which "
            "sources and equipment it covers, and whether it moves a "
            "compliance date or a state plan deadline."
        ),
    ),
    OfficialSource(
        source_id="epa-power-plant-ghg-standards",
        title="Greenhouse gas standards and guidelines for fossil fuel-fired power plants",
        authority="U.S. Environmental Protection Agency",
        jurisdiction="us",
        topics=("power-plants", "electricity", "utilities", "energy",
                "emissions", "air", "climate"),
        url=(
            "https://www.epa.gov/stationary-sources-air-pollution/"
            "greenhouse-gas-standards-and-guidelines-fossil-fuel-fired-power"
        ),
        published_on=None,
        screening_summary=(
            "EPA's page for the Clean Air Act carbon pollution standards for "
            "new and existing fossil fuel-fired power plants, including "
            "repeal and rescission actions and their effective dates."
        ),
        review_focus=(
            "Open the new action, confirm whether it is proposed or final, "
            "which units it covers, and whether it changes a compliance or "
            "state plan date."
        ),
    ),
    OfficialSource(
        source_id="epa-methane-super-emitter",
        title="Methane Super Emitter Program",
        authority="U.S. Environmental Protection Agency",
        jurisdiction="us",
        topics=("methane", "oil-gas", "energy", "emissions", "air",
                "climate"),
        url="https://www.epa.gov/compliance/methane-super-emitter-program",
        published_on=None,
        screening_summary=(
            "EPA's page for the program that lets approved third parties "
            "report large methane releases at oil and gas sites, with the "
            "program's implementation dates and notifier status."
        ),
        review_focus=(
            "Open the change, confirm any new implementation date, approved "
            "notifier or reporting duty for owners and operators."
        ),
    ),
)


_SOURCE_BY_ID = {source.source_id: source for source in OFFICIAL_SOURCES}
_ALLOWED_HOSTS = {
    (urlparse(source.url).hostname or "").lower()
    for source in OFFICIAL_SOURCES
}


class SourceFetchError(RuntimeError):
    """An official source could not be retrieved safely."""


class _VisibleTextParser(HTMLParser):
    _IGNORED = {
        "script", "style", "svg", "noscript", "nav", "header", "footer",
        "aside",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self._main_depth = 0
        self.parts: list[str] = []
        self.main_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._IGNORED:
            self._ignored_depth += 1
        if tag.lower() in {"main", "article"}:
            self._main_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._IGNORED and self._ignored_depth:
            self._ignored_depth -= 1
        if tag.lower() in {"main", "article"} and self._main_depth:
            self._main_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self.parts.append(data)
            if self._main_depth:
                self.main_parts.append(data)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_text(raw: str, content_type: str = "text/html") -> str:
    """Return stable visible text suitable for hashing and line diffs."""
    if "html" in content_type.lower() or "xml" in content_type.lower():
        parser = _VisibleTextParser()
        parser.feed(raw)
        selected = parser.main_parts if parser.main_parts else parser.parts
        raw = "\n".join(selected)
    lines = []
    for line in raw.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def _validate_final_url(source: OfficialSource, final_url: str) -> None:
    parsed = urlparse(final_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in _ALLOWED_HOSTS:
        raise SourceFetchError(
            f"unsafe redirect for {source.source_id}: {parsed.scheme}://{host}"
        )


def fetch_official_source(
    source: OfficialSource,
    *,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Fetch one registry-owned official source with bounded resources."""
    _validate_final_url(source, source.url)
    request = Request(
        source.url,
        headers={
            "Accept": "text/html,application/xhtml+xml,application/json,text/plain",
            "User-Agent": (
                "Viridis-Regulatory-Radar/0.2 "
                "(+https://viridisconservation.com)"
            ),
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            final_url = response.geturl()
            _validate_final_url(source, final_url)
            content_type = response.headers.get_content_type()
            charset = response.headers.get_content_charset() or "utf-8"
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise SourceFetchError(
                    f"source exceeds {MAX_RESPONSE_BYTES} bytes: {source.source_id}"
                )
            text = raw.decode(charset, errors="replace")
            normalized = normalize_text(text, content_type)
            if len(normalized) < 80:
                raise SourceFetchError(
                    f"source returned too little visible text: {source.source_id}"
                )
            return {
                "source_id": source.source_id,
                "title": source.title,
                "authority": source.authority,
                "jurisdiction": source.jurisdiction,
                "topics": list(source.topics),
                "source_url": source.url,
                "final_url": final_url,
                "retrieved_at": _utc_now(),
                "http_status": getattr(response, "status", 200),
                "content_type": content_type,
                "content_bytes": len(raw),
                "normalizer_version": NORMALIZER_VERSION,
                "published_on": source.published_on,
                "screening_summary": source.screening_summary,
                "review_focus": source.review_focus,
                "normalized_text": normalized,
                "sha256": sha256(normalized.encode("utf-8")).hexdigest(),
            }
    except SourceFetchError:
        raise
    except Exception as exc:
        raise SourceFetchError(f"{source.source_id}: {exc}") from exc


def select_sources(
    jurisdiction: str,
    topics: Iterable[str] = (),
    source_ids: Iterable[str] = (),
) -> list[OfficialSource]:
    requested_ids = tuple(source_ids)
    if requested_ids:
        unknown = sorted(set(requested_ids) - _SOURCE_BY_ID.keys())
        if unknown:
            raise ValueError(f"unknown official source ids: {unknown}")
        candidates = [_SOURCE_BY_ID[source_id] for source_id in requested_ids]
    else:
        included = {jurisdiction}
        if jurisdiction in {"us", "california"}:
            included.update({"us", "california"})
        if jurisdiction == "global":
            included.update(source.jurisdiction for source in OFFICIAL_SOURCES)
        candidates = [
            source for source in OFFICIAL_SOURCES
            if source.jurisdiction in included
        ]

    topic_set = {str(topic).strip().lower() for topic in topics if str(topic).strip()}
    if topic_set:
        candidates = [
            source for source in candidates
            if topic_set.intersection(source.topics)
        ]
    return sorted(candidates, key=lambda source: source.source_id)


def _file_sha(path: Path) -> str | None:
    if not path.exists():
        return None
    return sha256(path.read_bytes()).hexdigest()


def load_snapshot_store(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {"schema": SNAPSHOT_SCHEMA, "sources": {}}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != SNAPSHOT_SCHEMA:
        raise ValueError("unsupported regulatory source snapshot schema")
    if not isinstance(payload.get("sources"), dict):
        raise ValueError("regulatory source snapshot store has no source map")
    return payload


def save_snapshot_store(path: Path, snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    """Atomically persist snapshots and append a before/after hash journal."""
    path.parent.mkdir(parents=True, exist_ok=True)
    before_sha = _file_sha(path)
    payload = {
        "schema": SNAPSHOT_SCHEMA,
        "updated_at": _utc_now(),
        "sources": {
            snapshot["source_id"]: snapshot
            for snapshot in snapshots
        },
    }
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    after_sha = sha256(encoded).hexdigest()
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)

    journal_path = path.with_suffix(path.suffix + ".journal.jsonl")
    journal_record = {
        "schema": JOURNAL_SCHEMA,
        "written_at": _utc_now(),
        "path": str(path),
        "before_sha256": before_sha,
        "after_sha256": after_sha,
        "source_count": len(snapshots),
    }
    with journal_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(journal_record, sort_keys=True) + "\n")
    return journal_record


def _diff_excerpt(previous: str, current: str, word_limit: int = 25) -> list[str]:
    diff = unified_diff(
        previous.splitlines(),
        current.splitlines(),
        fromfile="previous",
        tofile="current",
        lineterm="",
        n=2,
    )
    lines = []
    remaining = word_limit
    for line in diff:
        if line.startswith(("---", "+++", "@@")):
            lines.append(line)
            continue
        words = line[1:].split() if line[:1] in {"+", "-", " "} else line.split()
        if not words:
            lines.append(line)
            continue
        selected = words[:remaining]
        prefix = line[:1] if line[:1] in {"+", "-", " "} else ""
        lines.append(prefix + " ".join(selected))
        remaining -= len(selected)
        if remaining <= 0:
            lines.append("... exact diff excerpt limited to 25 source words ...")
            break
    return lines


def collect_source_evidence(
    sources: list[OfficialSource],
    previous_store: dict[str, Any],
    *,
    fetcher: Callable[[OfficialSource], dict[str, Any]] = fetch_official_source,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch sources and return public evidence, persistable state, and errors."""
    previous_sources = previous_store.get("sources", {})
    evidence: list[dict[str, Any]] = []
    persisted: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for source in sources:
        try:
            snapshot = fetcher(source)
            normalized_text = str(snapshot["normalized_text"])
            previous = previous_sources.get(source.source_id)
            if not previous:
                change_status = "baseline_created"
                diff_excerpt: list[str] = []
            elif previous.get("normalizer_version") != snapshot.get(
                "normalizer_version"
            ):
                change_status = "baseline_reset_normalizer_changed"
                diff_excerpt = []
            elif previous.get("sha256") == snapshot.get("sha256"):
                change_status = "unchanged"
                diff_excerpt = []
            else:
                change_status = "changed"
                diff_excerpt = _diff_excerpt(
                    str(previous.get("normalized_text", "")), normalized_text
                )

            stored_snapshot = dict(snapshot)
            persisted.append(stored_snapshot)
            public_snapshot = {
                key: value for key, value in snapshot.items()
                if key != "normalized_text"
            }
            public_snapshot.update({
                "change_status": change_status,
                "content_excerpt": " ".join(normalized_text.split()[:25]),
                "diff_excerpt": diff_excerpt,
            })
            evidence.append(public_snapshot)
        except Exception as exc:
            errors.append({
                "source_id": source.source_id,
                "source_url": source.url,
                "error_type": type(exc).__name__,
                "message": str(exc),
            })
    return evidence, persisted, errors


# ---------------------------------------------------------------------------
# Change log (Radar Watch). The snapshot store keeps only the latest text of
# each source, so whoever observes a change first consumes it. The log keeps
# every detected change so any watcher can ask "what changed since my cursor".
#
# RW1  one change record per (source, previous sha, new sha); baselines and
#      normalizer resets are never recorded as changes
# RW2  append-only JSON lines; a record's seq is its 1-based line number
# RW6  a record carries hashes and the bounded diff excerpt, never the text
CHANGE_LOG_SCHEMA = "viridis-regulatory-change-log-v1"


def change_log_path(store_path: Path) -> Path:
    return store_path.with_suffix(store_path.suffix + ".changes.jsonl")


def load_change_log(store_path: Path | None) -> list[dict[str, Any]]:
    """Return every log record in order, each with its seq."""
    if store_path is None:
        return []
    path = change_log_path(store_path)
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                raise ValueError(f"regulatory change log has a blank line at {number}")
            record = json.loads(line)
            if record.get("schema") != CHANGE_LOG_SCHEMA:
                raise ValueError("unsupported regulatory change log schema")
            record["seq"] = number
            records.append(record)
    return records


def change_records_from_evidence(
    evidence: list[dict[str, Any]],
    previous_store: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build change records for evidence items whose text changed (RW1)."""
    previous_sources = previous_store.get("sources", {})
    records = []
    for item in evidence:
        if item.get("change_status") != "changed":
            continue
        previous = previous_sources.get(item["source_id"]) or {}
        previous_sha = str(previous.get("sha256") or "")
        event_id = sha256(
            f"{item['source_id']}|{previous_sha}|{item['sha256']}".encode("utf-8")
        ).hexdigest()
        records.append({
            "schema": CHANGE_LOG_SCHEMA,
            "type": "change",
            "event_id": event_id,
            "detected_at": item.get("retrieved_at") or _utc_now(),
            "source_id": item["source_id"],
            "title": item.get("title"),
            "authority": item.get("authority"),
            "jurisdiction": item.get("jurisdiction"),
            "topics": list(item.get("topics") or []),
            "source_url": item.get("source_url"),
            "previous_sha256": previous_sha,
            "previous_retrieved_at": previous.get("retrieved_at"),
            "sha256": item["sha256"],
            "diff_excerpt": list(item.get("diff_excerpt") or []),
            "review_focus": item.get("review_focus"),
        })
    return records


def sweep_record(
    checked: int,
    changed: int,
    failed: list[str],
    *,
    checked_ids: list[str] | None = None,
    baseline_ids: list[str] | None = None,
    failure_types: dict[str, str] | None = None,
) -> dict[str, Any]:
    """A sweep line in the change log.

    WG4  a sweep names the sources it actually retrieved (checked_source_ids),
         so a source registered after the sweep is never mistaken for one it
         checked; baseline_source_ids are first retrievals (nothing to compare
         yet); failure_types holds only the error class per failed source,
         never the error text.
    """
    record = {
        "schema": CHANGE_LOG_SCHEMA,
        "type": "sweep",
        "at": _utc_now(),
        "sources_checked": checked,
        "changed": changed,
        "failed_source_ids": sorted(failed),
    }
    if checked_ids is not None:
        record["checked_source_ids"] = sorted(checked_ids)
    if baseline_ids is not None:
        record["baseline_source_ids"] = sorted(baseline_ids)
    if failure_types is not None:
        record["failure_types"] = {
            str(key): str(value) for key, value in sorted(failure_types.items())
        }
    return record


def append_change_records(
    store_path: Path, records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Append records under an exclusive lock; skip change records already logged.

    Returns the records actually written, each with its seq.
    """
    if not records:
        return []
    path = change_log_path(store_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    written: list[dict[str, Any]] = []
    with path.open("a+", encoding="utf-8") as handle:
        try:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        except ImportError:  # platform without flock; single-writer deployments only
            pass
        handle.seek(0)
        seen: set[str] = set()
        count = 0
        for line in handle:
            if not line.strip():
                continue
            count += 1
            existing = json.loads(line)
            if existing.get("type") == "change":
                seen.add(str(existing.get("event_id")))
        handle.seek(0, os.SEEK_END)
        for record in records:
            if record.get("type") == "change":
                if record["event_id"] in seen:
                    continue
                seen.add(record["event_id"])
            stored = {key: value for key, value in record.items() if key != "seq"}
            handle.write(json.dumps(stored, sort_keys=True) + "\n")
            count += 1
            written.append({**stored, "seq": count})
        handle.flush()
        os.fsync(handle.fileno())
    return written


def public_source_catalog() -> list[dict[str, Any]]:
    return [asdict(source) for source in OFFICIAL_SOURCES]
