"""
Regulatory dataset for RegulatoryRadarCore.

Extracted from core._build_database by Nightkeeper 2026-04-20 (Night 20,
queue #3). Keeping data here and business logic in core.py means the
dataset can be updated without touching or risk-of-breaking the processing
code, and vice versa.

Design: no imports outside this package. All types (Regulation, Jurisdiction, Sector, datetime)
are injected by the caller via build_regulations(). This avoids the circular
import that would arise if this module imported from core.py.

Usage in core.py:
    from .data.regulations import build_regulations
    ...
    def _build_database(self) -> Dict[str, Regulation]:
        return build_regulations(Regulation, Jurisdiction, Sector, datetime)

Adding a new regulation: append a new entry to the dict returned below.
No other file needs to change. Entries for Australia, Canada, Japan,
Singapore and UK listed companies live in national_rules.py.
"""
from .national_rules import build_national_rules


def build_regulations(Regulation, Jurisdiction, Sector, datetime):
    """
    Return the full regulations database as {id: Regulation(...)}.

    All four type arguments are injected by the caller (core._build_database)
    to avoid circular imports — this package imports nothing from core.
    """
    regulations = {
        # ─── Foundation: global frameworks ────────────────────────────────
        "tnfd-disclosure-2024": Regulation(
            id="tnfd-disclosure-2024",
            name="TNFD Recommendations",
            jurisdiction=Jurisdiction.GLOBAL,
            sector=None,
            effective_date=datetime(2023, 9, 18),
            reporting_deadline=None,
            requirements=[
                "Assess nature-related risks and opportunities",
                "Disclose governance structure for nature oversight",
                "Provide biodiversity impact assessment",
                "Set science-based nature targets",
            ],
            penalties="No direct legal penalty unless incorporated into another binding regime",
            standards=["TNFD"],
            description="Voluntary global recommendations for nature-related financial disclosure",
            resource_link="https://tnfd.global/recommendations-of-the-tnfd/",
            legal_status="voluntary_framework",
            date_type="none",
            scope_note=(
                "TNFD is a voluntary disclosure framework, not a universal "
                "company reporting mandate."
            ),
            source_verified_on="2026-07-24",
        ),
        "kunming-montreal-biodiversity": Regulation(
            id="kunming-montreal-cbd",
            name="Kunming-Montreal Global Biodiversity Framework",
            jurisdiction=Jurisdiction.GLOBAL,
            sector=None,
            effective_date=datetime(2022, 12, 19),
            reporting_deadline=None,
            requirements=[
                "Implement nature-positive business practices",
                "Halt biodiversity loss by 2030",
                "Restore 30% of degraded ecosystems by 2030",
                "Reduce chemical pollution by 50%",
                "National biodiversity strategy implementation",
            ],
            penalties="No direct company penalty; implementation occurs through national measures",
            standards=["CBD", "GBF"],
            description="Intergovernmental framework for national action to halt and reverse biodiversity loss",
            resource_link="https://www.cbd.int/gbf",
            legal_status="intergovernmental_framework",
            date_type="none",
            scope_note=(
                "The framework binds parties at the international level; "
                "company obligations depend on national implementation."
            ),
            source_verified_on="2026-07-24",
        ),
        "article-6-carbon-market": Regulation(
            id="article-6-carbon",
            name="Paris Agreement Article 6 - International Carbon Markets",
            jurisdiction=Jurisdiction.GLOBAL,
            sector=None,
            effective_date=datetime(2021, 11, 1),
            reporting_deadline=None,
            requirements=[
                "Track carbon credit origin and authenticity",
                "Prevent double counting of emissions reductions",
                "Register and report carbon transactions",
                "Ensure environmental integrity of credits",
            ],
            penalties="No universal company penalty; mechanism-specific and national rules apply",
            standards=["Paris Agreement", "Article 6"],
            description="International framework for cross-border carbon credit trading and cooperation",
            resource_link="https://unfccc.int/process-and-meetings/the-paris-agreement/article-6",
            legal_status="intergovernmental_mechanism",
            date_type="none",
            scope_note=(
                "Relevant to participating states and authorised market "
                "mechanisms, not a general corporate reporting deadline."
            ),
            source_verified_on="2026-07-24",
        ),

        # ─── EU regulations ────────────────────────────────────────────────
        "csrd-reporting-2024": Regulation(
            id="csrd-reporting-2024",
            name="Corporate Sustainability Reporting Directive (CSRD) — Wave 1",
            jurisdiction=Jurisdiction.EU,
            sector=None,
            effective_date=datetime(2024, 1, 1),
            reporting_deadline=None,
            requirements=[
                "Double materiality assessment (impact and financial)",
                "Report on governance, strategy, risk management",
                "Comprehensive ESG metrics",
                "Climate science-based targets",
                "Third-party assurance",
            ],
            penalties="Member State enforcement and penalties vary by national transposition",
            standards=["CSRD", "ESRS"],
            description=(
                "EU sustainability reporting requirements currently applying "
                "to first-wave companies, for financial years starting in 2024 "
                "to 2026"
            ),
            resource_link="https://finance.ec.europa.eu/financial-markets/company-reporting-and-auditing/company-reporting/corporate-sustainability-reporting_en",
            legal_status="binding_scope_in_transition",
            date_type="none",
            scope_note=(
                "First-wave companies reported for financial year 2024 in "
                "2025. Directive (EU) 2026/470 limits the first wave to "
                "financial years starting in 2024 to 2026 and lets Member "
                "States exempt companies outside the new size test for 2025 "
                "and 2026. From 2027 only the new size test counts: see the "
                "entry for financial years from 2027."
            ),
            source_verified_on="2026-12-28",
        ),
        "eu-taxonomy-2023": Regulation(
            id="eu-taxonomy-2023",
            name="EU Taxonomy Regulation Amendment 2023",
            jurisdiction=Jurisdiction.EU,
            sector=None,
            effective_date=datetime(2023, 1, 1),
            reporting_deadline=None,
            requirements=[
                "Classify economic activities by environmental sustainability",
                "Report percentage of revenue from sustainable activities",
                "Monitor alignment with climate targets",
                "Track biodiversity and water indicators",
            ],
            penalties="Reporting non-compliance, investor exclusion, funding restrictions",
            standards=["EU Taxonomy"],
            description="Classification system for sustainable economic activities in EU, expanded to include biodiversity",
            resource_link="https://finance.ec.europa.eu/sustainable-finance/tools-and-standards/eu-taxonomy-sustainable-activities_en",
            legal_status="binding_scope_in_transition",
            date_type="none",
            scope_note=(
                "Disclosure obligations depend on the reporting entity and "
                "current CSRD/Taxonomy scope; there is no universal year-end "
                "deadline for all companies."
            ),
            source_verified_on="2026-07-24",
        ),

        # ─── US regulations ────────────────────────────────────────────────
        "sec-climate-disclosure-2023": Regulation(
            id="sec-climate-disclosure-2023",
            name="SEC 2024 Climate Disclosure Rule — stayed; rescission proposed",
            jurisdiction=Jurisdiction.US,
            sector=None,
            effective_date=datetime(2024, 5, 28),
            reporting_deadline=None,
            requirements=[
                "Disclose Scope 1 and Scope 2 greenhouse gas emissions",
                "Climate risk impact on business and financial performance",
                "Governance structure for climate risk management",
                "Quantitative climate scenario analysis for high-impact risks",
            ],
            penalties="No current compliance penalty while the rule remains stayed",
            standards=["SEC", "TCFD"],
            description=(
                "The 2024 federal climate-disclosure rule remains stayed; "
                "the SEC proposed rescinding it in full on 29 May 2026"
            ),
            resource_link="https://www.sec.gov/newsroom/press-releases/2026-49-sec-proposes-rescission-climate-related-disclosure-rules",
            legal_status="stayed_rescission_proposed",
            date_type="none",
            scope_note=(
                "Do not treat this rule as an active federal reporting "
                "deadline. State and existing materiality-based disclosure "
                "requirements may still apply."
            ),
            source_verified_on="2026-07-24",
        ),
        "california-climate-accountability": Regulation(
            id="ca-sb261-2026",
            name=(
                "California SB 261 — Climate risk reports; enforcement "
                "enjoined"),
            jurisdiction=Jurisdiction.CALIFORNIA,
            sector=None,
            effective_date=datetime(2023, 10, 7),
            reporting_deadline=datetime(2026, 1, 1),
            requirements=[
                "Publish a climate-related financial risk report",
                "Describe measures adopted to reduce and adapt to disclosed risk",
                "Use the TCFD framework or an equivalent standard",
                "Post the report publicly on the entity website",
            ],
            penalties=(
                "CARB states it will not enforce failure to post or submit "
                "SB 261 reports while the preliminary injunction "
                "remains in effect"),
            standards=["California SB 261", "TCFD"],
            description=(
                "Biennial climate-related financial risk reporting for covered "
                "entities doing business in California"
            ),
            resource_link=(
                "https://ww2.arb.ca.gov/public-comments/"
                "climate-related-financial-risk-reports-sb-261-docket"),
            legal_status="statutory_requirement_enforcement_enjoined",
            date_type="first_reporting_deadline",
            scope_note=(
                "On hold. On 2026-11-09 the Ninth Circuit (No. 25-5327) held "
                "that SB 261 likely violates the First Amendment and ordered "
                "preliminary relief; CARB's 2026-12-08 notice says it is not "
                "enforcing SB 261 reporting for now. The case is not final "
                "and the injunction could change. CARB's public docket accepts "
                "voluntary reports. Verify current litigation and "
                "entity-specific coverage before relying on this entry."
            ),
            source_verified_on="2026-12-25",
        ),

        # ─── UK regulations ────────────────────────────────────────────────
        "uk-biodiversity-net-gain": Regulation(
            id="uk-bng-2023",
            name="UK Biodiversity Net Gain (BNG) Mandate",
            jurisdiction=Jurisdiction.UK,
            sector=None,
            effective_date=datetime(2024, 2, 12),
            reporting_deadline=None,
            requirements=[
                "Achieve minimum 10% biodiversity net gain on development",
                "Habitat baseline assessment and monitoring",
                "Maintain significant on-site or off-site gains for at least 30 years",
                "Use Defra Biodiversity Net Gain metric",
            ],
            penalties="Planning enforcement may apply for breach of the biodiversity gain condition or legal agreement",
            standards=["BNG", "Environment Act 2021"],
            description="England requirement for at least 10% biodiversity net gain on non-exempt development",
            resource_link="https://www.gov.uk/guidance/understanding-biodiversity-net-gain",
            legal_status="binding",
            date_type="none",
            scope_note=(
                "Applies in England, subject to exemptions and separate rules "
                "for nationally significant infrastructure projects."
            ),
            source_verified_on="2026-07-24",
        ),

        # ─── 2025–2026 regulatory wave (backfilled Night 19, queue #3) ────
        # All entries below have effective_date or reporting_deadline within
        # the 365-day lookback window from 2026-04-19 so monitor_changes
        # surfaces them. These are the compliance deadlines Carbon-Bridge,
        # Proof-of-Conservation, and enterprise customers must respond to.

        "csrd-wave2-delayed-2028": Regulation(
            id="csrd-wave2-delayed-2028",
            name="CSRD from 2027 — companies over 1,000 employees and €450M turnover",
            jurisdiction=Jurisdiction.EU,
            sector=None,
            effective_date=datetime(2027, 1, 1),
            reporting_deadline=None,
            requirements=[
                "Confirm whether the undertaking or group is inside the revised CSRD size test",
                "Prepare a double materiality assessment where in scope",
                "Prepare an ESRS-compliant sustainability statement",
                "Third-party limited assurance",
            ],
            penalties="Member State enforcement and penalties vary by national transposition",
            standards=["CSRD", "ESRS"],
            description=(
                "EU sustainability reporting narrowed to the largest companies "
                "for financial years starting on or after 1 January 2027"
            ),
            resource_link="https://eur-lex.europa.eu/eli/dir/2026/470/oj/eng/pdf",
            legal_status="binding",
            date_type="none",
            scope_note=(
                "Directive (EU) 2026/470 of 24 February 2026 limits CSRD to "
                "undertakings and groups with net turnover above EUR 450 "
                "million and more than 1,000 employees on average. Separate "
                "turnover tests apply to non-EU groups. National laws put "
                "this into effect, so confirm the Member State's own dates."
            ),
            source_verified_on="2026-12-28",
            applicability_gate={
                "confirm_scope": (
                    "net turnover above EUR 450 million and more than 1,000 "
                    "employees on average, for the undertaking or its group"),
                "citation": "Directive (EU) 2026/470, Article 2(3) and 2(5)",
            },
        ),
        "eudr-full-effect-2025": Regulation(
            id="eudr-2025",
            name="EU Deforestation Regulation (EUDR) — large/medium application",
            jurisdiction=Jurisdiction.EU,
            sector=None,
            effective_date=datetime(2026, 12, 30),
            reporting_deadline=datetime(2026, 12, 30),
            requirements=[
                "Prove zero-deforestation supply chain (cut-off 2020-12-31)",
                "Geolocation of all production plots via polygons",
                "Due diligence statement (DDS) per shipment covering 7 commodities",
                "Cattle, cocoa, coffee, palm oil, rubber, soy, wood + derived products",
                "Supply chain traceability to plot of origin",
            ],
            penalties="Up to 4% EU turnover, goods confiscation, exclusion from public procurement",
            standards=["EUDR", "Regulation (EU) 2023/1115"],
            description="Requires covered commodities placed on or exported from the EU market to be deforestation-free and legally produced",
            resource_link="https://environment.ec.europa.eu/topics/forests/deforestation/regulation-deforestation-free-products_en",
            legal_status="binding_application_upcoming",
            date_type="application_date",
            scope_note=(
                "Applies from 30 December 2026 to large and medium operators "
                "and EUTR-covered small operators; other micro and small "
                "operators start 30 June 2027. Products added by the "
                "September 2026 delegated act start 30 December 2027."
            ),
            source_verified_on="2026-12-28",
        ),
        "cbam-definitive-2026": Regulation(
            id="cbam-definitive-2026",
            name="EU Carbon Border Adjustment Mechanism (CBAM) — Definitive Period",
            jurisdiction=Jurisdiction.EU,
            sector=None,
            effective_date=datetime(2026, 1, 1),
            reporting_deadline=datetime(2027, 9, 30),
            requirements=[
                "Import more than 50 tonnes annually of covered CBAM goods",
                "Hold authorised CBAM declarant status or a valid application reference",
                "Purchase and surrender CBAM certificates for embedded emissions",
                "Annual verified emissions declaration by CBAM authorized declarant",
                "Coverage: iron/steel, aluminium, cement, fertilisers, hydrogen, electricity",
                "Third-party verification by accredited verifier",
            ],
            penalties="€100/tCO2e plus underpayment × 3 for non-compliance; import blocking",
            standards=["CBAM", "Regulation (EU) 2023/956"],
            description="EU carbon-border regime in force for covered imports from 1 January 2026",
            resource_link="https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism/cbam-communication-and-faqs_en",
            legal_status="binding",
            date_type="first_declaration_and_surrender_deadline",
            scope_note=(
                "The first declaration and certificate surrender for 2026 "
                "imports is due 30 September 2027. Certificate purchases "
                "begin in February 2027."
            ),
            source_verified_on="2026-07-24",
        ),
        "ca-sb253-first-filing-2026": Regulation(
            id="ca-sb253-2026",
            name="California SB 253 — First Mandatory Scope 1+2 Filing",
            jurisdiction=Jurisdiction.CALIFORNIA,
            sector=None,
            effective_date=datetime(2026, 10, 12),
            reporting_deadline=datetime(2026, 11, 10),
            requirements=[
                "First mandatory Scope 1 and Scope 2 GHG disclosure for entities with >$1B revenue",
                "CARB accepts 2026 submissions with or without limited assurance (reasonable assurance from 2030)",
                "GHG Protocol aligned reporting",
                "California-specific data granularity",
            ],
            penalties="Up to $500,000/year administrative penalties (CARB enforcement)",
            standards=["California Climate Code", "GHG Protocol"],
            description="California mandatory Scope 1 and Scope 2 emissions filing for covered entities in 2026",
            resource_link="https://ww2.arb.ca.gov/news/carb-approves-climate-transparency-regulation-entities-doing-business-california",
            legal_status="binding",
            date_type="first_reporting_deadline",
            scope_note=(
                "Applies to business entities formed under U.S. state, DC or "
                "federal law that do business in California with revenue over "
                "$1 billion, measured as the lesser of the two previous fiscal "
                "years; tax-exempt non-profits, insurers, government-owned "
                "entities and entities whose only California activity is "
                "wholesale electricity or payroll are exempt. CARB's "
                "Initial Regulation (17 CCR 96070-96077) took effect "
                "2026-10-12 and set the first Scope 1+2 deadline to "
                "2026-11-10 (moved from 2026-08-10). Entities not collecting "
                "Scope 1+2 data as of 2024-12-05 could file a statement of "
                "non-reporting for the first year. For the report due in 2027, "
                "CARB's 2026-12-08 Enforcement Notice accepts prior fiscal "
                "year Scope 1+2 emissions that can be determined from data "
                "held or being collected on that date, assured or not, or a "
                "letterhead statement that there was none; sending neither may "
                "lead to enforcement. CARB has not set a 2027 due date in that "
                "notice or its 2026-12-15 update; proposed rules for 2027 "
                "onward, with limited assurance, are expected in the first "
                "half of 2027. Scope 3 is not required while a preliminary "
                "injunction is in effect (Ninth Circuit No. 25-5327, "
                "2026-11-09)."
            ),
            source_verified_on="2026-12-25",
            # A6: applicability gate. 17 CCR 96072(a)(11): a "reporting
            # entity" is a partnership, corporation, LLC or other business
            # entity with total annual revenues in excess of $1,000,000,000
            # that does business in California; revenue is the lesser of the
            # entity's two previous fiscal years (gross receipts, R&T Code
            # 25120(f)(2), per 96072(a)(13)). H&S Code 38532(b)(2) adds
            # formation under the law of a US state, DC or an Act of
            # Congress. 96071(b) lists the exempt entities.
            applicability_gate={
                "revenue_exceeds_usd": 1_000_000_000,
                "revenue_fiscal_years": 2,
                "entity_conditions": [
                    "entity_form",
                    "formed_under_us_law",
                    "does_business_in_california",
                    "exemption",
                ],
                "citation": (
                    "17 CCR 96071(b), 96072(a)(8), (a)(11), (a)(13); "
                    "Cal. Health & Safety Code 38532(b)(2)"
                ),
            },
        ),
        "tnfd-sector-guidance-2025": Regulation(
            id="tnfd-sector-2025",
            name="TNFD Sector Guidance — Financial & Nature-Sensitive Sectors",
            jurisdiction=Jurisdiction.GLOBAL,
            sector=None,
            effective_date=datetime(2025, 4, 1),
            reporting_deadline=None,
            requirements=[
                "Apply TNFD LEAP approach with sector-specific materiality",
                "Financial sector: portfolio-level nature-related exposure disclosure",
                "Ag/forestry/fisheries: dependency and impact pathway quantification",
                "Extractives: site-level biodiversity footprint per operation",
            ],
            penalties="No direct legal penalty unless incorporated into another binding regime",
            standards=["TNFD", "ISSB S2", "GBF"],
            description="TNFD expands from cross-sector recommendations to sector-specific guidance covering financials and 8 highest-impact sectors",
            resource_link="https://tnfd.global/recommendations-of-the-tnfd/sector-guidance/",
            legal_status="voluntary_framework",
            date_type="none",
            scope_note="Voluntary guidance, not a universal reporting deadline.",
            source_verified_on="2026-07-24",
        ),
        "uk-sdr-asset-managers-2025": Regulation(
            id="uk-sdr-2025",
            name="UK Sustainability Disclosure Requirements (SDR) — Asset Managers",
            jurisdiction=Jurisdiction.UK,
            sector=None,
            effective_date=datetime(2025, 12, 2),
            reporting_deadline=None,
            requirements=[
                "Use one of 4 approved SDR labels (Focus, Improvers, Impact, Mixed Goals) or no label",
                "Anti-greenwashing rule applies to all FCA-regulated firms",
                "Consumer-facing product disclosures (2-page summary)",
                "Pre-contractual and ongoing sustainability disclosures",
                "Entity-level public product report",
            ],
            penalties="FCA supervisory or enforcement action may apply for breaches of binding rules",
            standards=["UK SDR", "FCA ESG Sourcebook"],
            description="UK regime for sustainable investment labels and anti-greenwashing, phased through 2024-2026 for asset managers and products",
            resource_link="https://www.fca.org.uk/firms/climate-change-and-sustainable-finance/sustainability-disclosure-requirements-sdr-regime",
            legal_status="binding_with_voluntary_labels",
            date_type="none",
            scope_note=(
                "Mandatory naming, marketing and disclosure rules apply to "
                "in-scope firms; use of an SDR investment label is voluntary."
            ),
            source_verified_on="2026-07-24",
        ),
    }
    regulations.update(
        build_national_rules(Regulation, Jurisdiction, Sector, datetime))
    return regulations
