"""Authoritative-source monitoring for Regulatory Radar.

The source registry is code-owned. Callers cannot supply arbitrary URLs, which
keeps the network boundary auditable and prevents the evidence-pack surface
from becoming an SSRF proxy. Snapshot persistence is optional and journaled.
"""

from __future__ import annotations

import codecs
from concurrent.futures import ThreadPoolExecutor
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
    # NS1 (2026-12-29): the regulators' own pages for the national rules in
    # data/national_rules.py. Each page was read with this module's own
    # fetcher before it was added (scripts/radar_source_probe.py).
    OfficialSource(
        source_id="au-asic-who-must-report",
        title="Who must prepare a sustainability report",
        authority="Australian Securities and Investments Commission",
        jurisdiction="au",
        topics=(
            "climate", "disclosure", "reporting", "emissions", "aasb-s2",
            "issb",
        ),
        url=(
            "https://www.asic.gov.au/regulatory-resources/sustainability-"
            "reporting/for-preparers-of-sustainability-reports/who-must-"
            "prepare-a-sustainability-report"
        ),
        published_on=None,
        screening_summary=(
            "ASIC's page sets out which entities must prepare a "
            "sustainability report under Chapter 2M of the Corporations Act, "
            "the three thresholds in section 292A and the three phased "
            "reporting groups."
        ),
        review_focus=(
            "Check the thresholds, the group and the first financial year it "
            "applies to, and any entity listed as not required to report."
        ),
    ),
    OfficialSource(
        source_id="au-cer-nger-scheme",
        title="National Greenhouse and Energy Reporting Scheme",
        authority="Clean Energy Regulator (Australia)",
        jurisdiction="au",
        topics=(
            "climate", "emissions", "greenhouse-gas", "reporting", "energy",
            "nger", "safeguard",
        ),
        url=(
            "https://cer.gov.au/schemes/national-greenhouse-and-energy-"
            "reporting-scheme"
        ),
        published_on=None,
        screening_summary=(
            "The regulator's main page for the NGER scheme carries its "
            "announcements, legislation amendments for each reporting year "
            "and links to the Safeguard Mechanism."
        ),
        review_focus=(
            "Open the new announcement, confirm which reporting year it "
            "covers and whether it changes a method, a threshold or a "
            "deadline."
        ),
    ),
    OfficialSource(
        source_id="au-cer-nger-reporting",
        title="Report emissions and energy under the NGER scheme",
        authority="Clean Energy Regulator (Australia)",
        jurisdiction="au",
        topics=(
            "climate", "emissions", "greenhouse-gas", "reporting", "energy",
            "nger",
        ),
        url=(
            "https://cer.gov.au/schemes/national-greenhouse-and-energy-"
            "reporting-scheme/report-emissions-and-energy"
        ),
        published_on=None,
        screening_summary=(
            "The page explains the annual NGER report: who submits it, the "
            "types of report, the 31 October deadline and how long records "
            "are kept."
        ),
        review_focus=(
            "Confirm the deadline for the current year, the report type that "
            "applies and any change to the reporting system."
        ),
    ),
    OfficialSource(
        source_id="ca-eccc-ghgrp-reporting",
        title="Greenhouse Gas Reporting Program: facility reporting",
        authority="Environment and Climate Change Canada",
        jurisdiction="ca",
        topics=(
            "climate", "emissions", "greenhouse-gas", "reporting", "energy",
            "ghgrp",
        ),
        url=(
            "https://www.canada.ca/en/environment-climate-change/services/"
            "climate-change/greenhouse-gas-emissions/facility-reporting/"
            "reporting.html"
        ),
        published_on=None,
        screening_summary=(
            "The page carries the annual reporting date for Canadian "
            "facilities, the Canada Gazette notices that set the reporting "
            "duty, and the reporting system."
        ),
        review_focus=(
            "Check the notice for the current data year, its threshold and "
            "methods, and the reporting date."
        ),
    ),
    OfficialSource(
        source_id="ca-osfi-b15",
        title="Guideline B-15: Climate Risk Management",
        authority="Office of the Superintendent of Financial Institutions",
        jurisdiction="ca",
        topics=(
            "climate", "disclosure", "reporting", "emissions",
            "climate-risk", "finance", "banking", "insurance",
        ),
        url=(
            "https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/"
            "climate-risk-management"
        ),
        published_on="2025-03-07",
        screening_summary=(
            "OSFI's guideline sets climate risk management and disclosure "
            "expectations for federally regulated financial institutions, "
            "with start dates that differ by type of institution."
        ),
        review_focus=(
            "Check which start date applies to the type of institution, and "
            "any disclosure item whose date is still to be set."
        ),
    ),
    OfficialSource(
        source_id="ca-bcsc-csa-climate-pause",
        title="Update on climate-related and diversity-related disclosure projects",
        authority="British Columbia Securities Commission",
        jurisdiction="ca",
        topics=(
            "climate", "disclosure", "reporting", "securities",
        ),
        url=(
            "https://www.bcsc.bc.ca/about/media-room/news-releases/2025/22-"
            "csa-updates-market-on-approach-to-climate-related-and-"
            "diversity-related-disclosure-projects"
        ),
        published_on="2025-04-23",
        screening_summary=(
            "The securities regulators say they paused work on a mandatory "
            "climate disclosure rule, and that existing duties to disclose "
            "material climate-related risks still apply."
        ),
        review_focus=(
            "Confirm that the pause still stands and review material climate "
            "risk disclosure under the existing securities rules."
        ),
    ),
    OfficialSource(
        source_id="jp-fsa-ssbj-ordinance",
        title="Cabinet Office Ordinance requiring SSBJ sustainability disclosure",
        authority="Financial Services Agency (Japan)",
        jurisdiction="jp",
        topics=(
            "climate", "disclosure", "reporting", "emissions", "ssbj",
            "issb", "securities",
        ),
        url="https://www.fsa.go.jp/news/r7/shouken/20260220/20260220.html",
        published_on="2026-02-20",
        screening_summary=(
            "The FSA's notice (in Japanese) announces the disclosure "
            "ordinance amendments that require SSBJ-based reporting by the "
            "largest Prime Market companies, with later updates to the "
            "notice."
        ),
        review_focus=(
            "Check the average market capitalisation group, the first fiscal "
            "year it applies to, and any correction or guideline added to the "
            "notice."
        ),
    ),
    OfficialSource(
        source_id="jp-moe-ghg-reporting",
        title="Greenhouse gas accounting, reporting and publication system",
        authority="Ministry of the Environment (Japan)",
        jurisdiction="jp",
        topics=(
            "climate", "emissions", "greenhouse-gas", "reporting", "energy",
        ),
        url="https://policies.env.go.jp/earth/ghg-santeikohyo/about.html",
        published_on=None,
        screening_summary=(
            "The page (in Japanese) describes who must calculate and report "
            "greenhouse gas emissions every year under the Act on Promotion "
            "of Global Warming Countermeasures, the thresholds and the "
            "reporting dates."
        ),
        review_focus=(
            "Check the energy use and gas thresholds, the headcount test and "
            "the reporting date for the type of emitter."
        ),
    ),
    OfficialSource(
        source_id="sg-acra-sustainability-timeline",
        title="Sustainability reporting and assurance requirements",
        authority="Accounting and Corporate Regulatory Authority (Singapore)",
        jurisdiction="sg",
        topics=(
            "climate", "disclosure", "reporting", "emissions", "issb",
            "assurance",
        ),
        url=(
            "https://www.acra.gov.sg/regulations/sustainability-reporting/"
            "requirements-timeline/"
        ),
        published_on=None,
        screening_summary=(
            "ACRA's page sets out who must report, when each climate "
            "disclosure and assurance requirement starts for listed and large "
            "non-listed companies, and the exemptions."
        ),
        review_focus=(
            "Check the company's listing status and size group, the first "
            "financial year for each disclosure, and any exemption."
        ),
    ),
    OfficialSource(
        source_id="sg-nccs-carbon-tax",
        title="Carbon tax",
        authority="National Climate Change Secretariat (Singapore)",
        jurisdiction="sg",
        topics=(
            "climate", "emissions", "greenhouse-gas", "reporting", "energy",
            "carbon-tax", "carbon-price", "carbon-credits",
        ),
        url=(
            "https://www.nccs.gov.sg/singapores-climate-action/mitigation-"
            "efforts/carbontax/"
        ),
        published_on=None,
        screening_summary=(
            "The government's page gives the carbon tax rate for each year, "
            "the emission threshold for taxable facilities, the rules for "
            "international carbon credits and the transition framework."
        ),
        review_focus=(
            "Check the facility's emissions against the threshold, the rate "
            "for the emissions year and the credit limit. Report and "
            "monitoring plan dates are on the National Environment Agency's "
            "site."
        ),
    ),
    OfficialSource(
        source_id="uk-fca-climate-reporting",
        title="Climate and sustainability reporting requirements",
        authority="Financial Conduct Authority (UK)",
        jurisdiction="uk",
        topics=(
            "climate", "disclosure", "reporting", "emissions", "uk-srs",
            "issb", "tcfd", "listing",
        ),
        url=(
            "https://www.fca.org.uk/firms/climate-change-sustainable-"
            "finance/reporting-requirements"
        ),
        published_on=None,
        screening_summary=(
            "The FCA's page sets out climate and sustainability reporting "
            "rules for listed companies and regulated firms, including the UK "
            "SRS listing rules for periods starting on or after 1 January "
            "2027."
        ),
        review_focus=(
            "Check the listing category, the first accounting period, the "
            "reliefs and what must be explained when a disclosure is left "
            "out."
        ),
    ),
    OfficialSource(
        source_id="uk-fca-sdr",
        title="Sustainability Disclosure Requirements (SDR) regime",
        authority="Financial Conduct Authority (UK)",
        jurisdiction="uk",
        topics=(
            "disclosure", "reporting", "sdr", "finance", "labels",
            "asset-management",
        ),
        url=(
            "https://www.fca.org.uk/firms/climate-change-and-sustainable-"
            "finance/sustainability-disclosure-requirements-sdr-regime"
        ),
        published_on=None,
        screening_summary=(
            "The FCA's page covers the naming, marketing and disclosure rules "
            "for asset managers, the voluntary investment labels, duties for "
            "distributors and the anti-greenwashing rule for all authorised "
            "firms."
        ),
        review_focus=(
            "Check whether the firm or product is in scope, which label or "
            "naming rule applies, and any new handbook change or date."
        ),
    ),
    OfficialSource(
        source_id="uk-gov-srs",
        title="UK Sustainability Reporting Standards",
        authority="Department for Business and Trade (UK)",
        jurisdiction="uk",
        topics=(
            "climate", "disclosure", "reporting", "emissions", "uk-srs",
            "issb",
        ),
        url=(
            "https://www.gov.uk/guidance/uk-sustainability-reporting-"
            "standards"
        ),
        published_on=None,
        screening_summary=(
            "The government's page for UK SRS S1 and S2 says who can use "
            "them, how the FCA listing rules refer to them, and whether wider "
            "requirements are planned."
        ),
        review_focus=(
            "Check whether use is still voluntary for the company and whether "
            "a new duty has been proposed for large companies."
        ),
    ),
    OfficialSource(
        source_id="uk-gov-cbam",
        title="Prepare for the Carbon Border Adjustment Mechanism (CBAM)",
        authority="HM Revenue & Customs (UK)",
        jurisdiction="uk",
        topics=(
            "cbam", "customs", "carbon-border", "emissions", "trade",
            "climate",
        ),
        url=(
            "https://www.gov.uk/government/collections/carbon-border-"
            "adjustment-mechanism"
        ),
        published_on=None,
        screening_summary=(
            "The collection links the government's guidance on the UK CBAM "
            "that starts on 1 January 2027: goods in scope, records, "
            "registration, rates and reliefs, and legislation."
        ),
        review_focus=(
            "Open the new guidance and check which goods and importers it "
            "covers, what records are needed and when registration opens."
        ),
    ),
    OfficialSource(
        source_id="uk-defra-biodiversity-net-gain",
        title="Understanding biodiversity net gain",
        authority="Department for Environment, Food & Rural Affairs (UK)",
        jurisdiction="uk",
        topics=(
            "biodiversity", "nature", "habitat", "land-use", "planning",
        ),
        url=(
            "https://www.gov.uk/guidance/understanding-biodiversity-net-"
            "gain"
        ),
        published_on=None,
        screening_summary=(
            "The government's guidance explains the 10 percent biodiversity "
            "net gain requirement for development in England, who it applies "
            "to and how it is met."
        ),
        review_focus=(
            "Check the exemptions, the treatment of major infrastructure "
            "projects and any new start date."
        ),
    ),
)


# NS7: official pages this reader cannot read. A site that refuses automated
# readers is left alone, never read by another route; a pack or watch for the
# country names the page instead, so its silence is not taken for "no change".
@dataclass(frozen=True)
class UnreadPage:
    jurisdiction: str
    title: str
    authority: str
    url: str
    reason: str


_REFUSES = "the site refused our automated reader"
UNREAD_OFFICIAL_PAGES: tuple[UnreadPage, ...] = (
    UnreadPage(
        jurisdiction="ca",
        title="Effective dates of the Canadian Sustainability Disclosure Standards",
        authority="Financial Reporting & Assurance Standards Canada",
        url="https://www.frascanada.ca/en/sustainability/effective-dates",
        reason=_REFUSES,
    ),
    UnreadPage(
        jurisdiction="jp",
        title="Emissions trading system under the GX Promotion Act",
        authority="Ministry of Economy, Trade and Industry (Japan)",
        url=("https://www.meti.go.jp/policy/energy_environment/"
             "global_warming/ets.html"),
        reason=_REFUSES,
    ),
    UnreadPage(
        jurisdiction="sg",
        title="Measuring and reporting greenhouse gas emissions",
        authority="National Environment Agency (Singapore)",
        url=("https://www.nea.gov.sg/service-and-information/climate-change/"
             "carbon-tax/measuring-reporting-ghg-emissions"),
        reason="the page returned no readable text to our automated reader",
    ),
)


def unread_pages(jurisdiction: str) -> list[dict[str, str]]:
    return [asdict(page) for page in UNREAD_OFFICIAL_PAGES
            if jurisdiction in (page.jurisdiction, "global")]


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


_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([a-z0-9_\-]+)", re.I)


# Pages labelled Shift_JIS use Windows' superset of it, as browsers assume.
_READ_AS = {"shift_jis": "cp932", "shift-jis": "cp932", "sjis": "cp932",
            "x-sjis": "cp932"}


def _charset(declared: str | None, raw: bytes) -> str:
    """NS5: the header's charset, else the one the page declares in its own
    head (Japanese ministries may omit it from the header), else UTF-8."""
    if declared:
        return _READ_AS.get(declared.lower(), declared)
    found = _META_CHARSET.search(raw[:4096])
    if found:
        name = found.group(1).decode("ascii")
        name = _READ_AS.get(name.lower(), name)
        try:
            codecs.lookup(name)
            return name
        except LookupError:
            pass
    return "utf-8"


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
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            charset = _charset(response.headers.get_content_charset(), raw)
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


def topics_for(jurisdiction: str) -> list[str]:
    """Every topic that selects at least one page for this jurisdiction."""
    return sorted({topic for source in select_sources(jurisdiction)
                   for topic in source.topics})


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


# NS4: 25 words bound an excerpt only where words are separated by spaces. A
# Japanese page has almost none, so a character bound applies as well.
EXCERPT_CHAR_LIMIT = 300


def _content_excerpt(text: str, word_limit: int = 25) -> str:
    return " ".join(text.split()[:word_limit])[:EXCERPT_CHAR_LIMIT]


def _from_difference(line: str, other: str, lead: int = 30) -> str:
    """The line from shortly before its first difference with its counterpart."""
    same = len(os.path.commonprefix([line, other]))
    start = max(0, same - lead)
    if not start:
        return line
    space = line.find(" ", start, same)
    return "\u2026" + (line[space + 1:] if space >= 0 else line[start:])


def _diff_excerpt(previous: str, current: str, word_limit: int = 25) -> list[str]:
    """NS8: the whole budget goes to text that changed. Unchanged lines are
    never quoted, a long line starts near its first difference, and removed
    text takes at most half of what is left, so the new text is always seen."""
    diff = list(unified_diff(
        previous.splitlines(), current.splitlines(),
        fromfile="previous", tofile="current", lineterm="", n=0))
    lines = diff[:2]                       # the two file headers, by position
    hunks: list[tuple[str, list[str], list[str]]] = []
    for line in diff[2:]:                  # n=0: every other line is @@, - or +
        if line[:1] == "-":
            hunks[-1][1].append(line[1:])
        elif line[:1] == "+":
            hunks[-1][2].append(line[1:])
        else:
            hunks.append((line, [], []))
    words, characters = word_limit, EXCERPT_CHAR_LIMIT

    def quote(sign: str, texts: list[str], word_cap: int, char_cap: int) -> bool:
        """Quote within the caps; False when something was left out."""
        nonlocal words, characters
        for text in texts:
            given = text.split()
            kept = " ".join(given[:word_cap])[:char_cap]
            if kept:
                lines.append(sign + kept)
            used = min(len(given), word_cap)
            word_cap, words = word_cap - used, words - used
            char_cap, characters = char_cap - len(kept), characters - len(kept)
            if len(kept) < len(" ".join(given)):
                return False
        return True

    for header, removed, added in hunks:
        if words <= 0 or characters <= 0:
            whole = False
        else:
            pairs = min(len(removed), len(added))
            old = [_from_difference(text, added[i]) if i < pairs else text
                   for i, text in enumerate(removed)]
            new = [_from_difference(text, removed[i]) if i < pairs else text
                   for i, text in enumerate(added)]
            lines.append(header)
            share = 2 if new else 1
            whole = quote("-", old, words // share, characters // share)
            whole = quote("+", new, words, characters) and whole
        if not whole:
            lines.append(
                f"... exact diff excerpt limited to {word_limit} source words "
                f"and {EXCERPT_CHAR_LIMIT} characters ...")
            break
    return lines


MAX_PARALLEL_HOSTS = 6


def _retrieve_all(
    sources: list[OfficialSource],
    fetcher: Callable[[OfficialSource], dict[str, Any]],
) -> list[dict[str, Any] | Exception]:
    """NS6: one result or error per source, in the order given. Different
    regulators are read side by side; one regulator's pages are read one at a
    time, so a longer registry does not make a call slower or crowd a site."""
    by_host: dict[str, list[int]] = {}
    for index, source in enumerate(sources):
        by_host.setdefault(urlparse(source.url).hostname or "", []).append(index)
    results: list[Any] = [None] * len(sources)

    def read_host(indexes: list[int]) -> None:
        for index in indexes:
            try:
                results[index] = fetcher(sources[index])
            except Exception as exc:
                results[index] = exc

    if len(by_host) <= 1:
        for indexes in by_host.values():
            read_host(indexes)
        return results
    with ThreadPoolExecutor(
            max_workers=min(MAX_PARALLEL_HOSTS, len(by_host))) as pool:
        list(pool.map(read_host, by_host.values()))
    return results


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
    for source, outcome in zip(sources, _retrieve_all(sources, fetcher)):
        try:
            if isinstance(outcome, Exception):
                raise outcome
            snapshot = outcome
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
                "content_excerpt": _content_excerpt(normalized_text),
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
