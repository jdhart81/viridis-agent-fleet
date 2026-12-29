"""National rules for Australia, Canada, Japan, Singapore and UK issuers.

Split from regulations.py so each country's entries can be re-checked on
their own. Same design: zero imports, every type injected by the caller.

Invariants (tests/test_national_rules.py):

  NR1 Every jurisdiction the tool accepts returns at least one rule of its
      own, not only the global frameworks.
  NR2 Every entry links an official regulator, government or standard-setter
      page and carries the date that page was checked.
  NR3 A binding entry whose reach depends on size, listing or emissions
      carries a `confirm_scope` gate. assess_compliance never counts it as an
      obligation from a company name alone; it shows the test instead.
  NR4 A paused, voluntary or not-yet-legislated item never reads as binding.
  NR5 A key date is stated only where the source fixes one. Dates that follow
      a company's own year end name the year end they assume.
"""

CHECKED = "2026-12-28"


def build_national_rules(Regulation, Jurisdiction, Sector, datetime):
    """Return the national entries as {id: Regulation(...)}."""
    rules = [
        # ─── Australia ────────────────────────────────────────────────────
        Regulation(
            id="australia-climate-report-group1",
            name="Australia climate reporting Group 1 — largest companies (AASB S2)",
            jurisdiction=Jurisdiction.AUSTRALIA,
            sector=None,
            effective_date=datetime(2025, 1, 1),
            reporting_deadline=None,
            requirements=[
                "Lodge an annual sustainability report with ASIC beside the financial report",
                "Climate disclosures under AASB S2: governance, strategy, risk management, metrics and targets",
                "Report Scope 1 and Scope 2 emissions",
                "Audit of the sustainability report, phased in to 30 June 2030",
            ],
            penalties="Corporations Act 2001 penalties apply; time-limited protection covers Scope 3, scenario analysis and transition plan statements",
            standards=["AASB S2", "ISSB S2", "Corporations Act 2001"],
            description="Mandatory climate reporting by Australia's largest companies, for financial years starting on or after 1 January 2025",
            resource_link="https://www.asic.gov.au/regulatory-resources/sustainability-reporting/for-preparers-of-sustainability-reports/who-must-prepare-a-sustainability-report",
            legal_status="binding",
            date_type="none",
            scope_note=(
                "Applies to entities that must prepare a Chapter 2M financial "
                "report and meet two of three: consolidated revenue of A$500 "
                "million or more, gross assets of A$1 billion or more, 500 or "
                "more employees; and to NGER-registered corporations whose "
                "group meets the NGER Act s13(1)(a) threshold. The report is "
                "due within 3 months of year end for disclosing entities and "
                "4 months for others."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "two of three: revenue A$500 million or more, gross "
                    "assets A$1 billion or more, 500 or more employees; or an "
                    "NGER group over the s13(1)(a) threshold"),
                "citation": "Corporations Act 2001 s292A; ASIC RG 280 Table 2",
            },
        ),
        Regulation(
            id="australia-climate-report-group2",
            name="Australia climate reporting Group 2 — mid-size companies and large funds (AASB S2)",
            jurisdiction=Jurisdiction.AUSTRALIA,
            sector=None,
            effective_date=datetime(2026, 7, 1),
            reporting_deadline=datetime(2027, 9, 30),
            requirements=[
                "Lodge an annual sustainability report with ASIC beside the financial report",
                "Climate disclosures under AASB S2: governance, strategy, risk management, metrics and targets",
                "Report Scope 1 and Scope 2 emissions",
                "Audit of the sustainability report, phased in to 30 June 2030",
            ],
            penalties="Corporations Act 2001 penalties apply; time-limited protection covers Scope 3, scenario analysis and transition plan statements",
            standards=["AASB S2", "ISSB S2", "Corporations Act 2001"],
            description="Climate reporting widens to mid-size Australian companies and large funds, for financial years starting on or after 1 July 2026",
            resource_link="https://www.asic.gov.au/regulatory-resources/sustainability-reporting/for-preparers-of-sustainability-reports/who-must-prepare-a-sustainability-report",
            legal_status="binding",
            date_type="first_lodgement_for_30_june_2027_year_end",
            scope_note=(
                "The date shown is for disclosing entities, schemes and "
                "superannuation entities with a 30 June 2027 year end (3 "
                "months); other entities with that year end have until 31 "
                "October 2027 (4 months). Applies to entities that must "
                "prepare a Chapter 2M financial report and meet two of three: "
                "consolidated revenue of A$200 million or more, gross assets "
                "of A$500 million or more, 250 or more employees; to all "
                "other NGER-registered corporations; and to registered "
                "schemes, superannuation entities and retail CCIVs with "
                "assets of A$5 billion or more."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "two of three: revenue A$200 million or more, gross "
                    "assets A$500 million or more, 250 or more employees; or "
                    "NGER registration; or a fund with assets of A$5 billion "
                    "or more"),
                "citation": "Corporations Act 2001 s292A; ASIC RG 280 Table 2",
            },
        ),
        Regulation(
            id="australia-climate-report-group3",
            name="Australia climate reporting Group 3 — smaller companies from July 2027 (AASB S2)",
            jurisdiction=Jurisdiction.AUSTRALIA,
            sector=None,
            effective_date=datetime(2027, 7, 1),
            reporting_deadline=datetime(2028, 9, 30),
            requirements=[
                "Lodge an annual sustainability report with ASIC beside the financial report",
                "Climate disclosures under AASB S2, or a statement that there are no material climate risks or opportunities and why",
                "Report Scope 1 and Scope 2 emissions where climate risks or opportunities are material",
            ],
            penalties="Corporations Act 2001 penalties apply",
            standards=["AASB S2", "ISSB S2", "Corporations Act 2001"],
            description="Climate reporting reaches smaller Australian companies, for financial years starting on or after 1 July 2027",
            resource_link="https://www.asic.gov.au/about-asic/news-centre/news-items/asic-updates-guidance-for-financial-and-sustainability-reporting-to-reflect-new-thresholds",
            legal_status="binding",
            date_type="first_lodgement_for_30_june_2028_year_end",
            scope_note=(
                "The date shown is for disclosing entities with a 30 June "
                "2028 year end; other entities with that year end have until "
                "31 October 2028. Applies to entities that must prepare a "
                "Chapter 2M financial report and meet two of three: "
                "consolidated revenue of A$100 million or more (was A$50 "
                "million), gross assets of A$50 million or more (was A$25 "
                "million), 100 or more employees. The thresholds were raised "
                "in December 2026; ASIC notes the regulations can still be "
                "disallowed by Parliament."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "two of three: revenue A$100 million or more, gross "
                    "assets A$50 million or more, 100 or more employees"),
                "citation": "Corporations Act 2001 s292A; ASIC RG 280 Table 2 (December 2026)",
            },
        ),
        Regulation(
            id="australia-nger",
            name="Australia National Greenhouse and Energy Reporting (NGER) scheme",
            jurisdiction=Jurisdiction.AUSTRALIA,
            sector=None,
            effective_date=datetime(2008, 7, 1),
            reporting_deadline=datetime(2027, 10, 31),
            requirements=[
                "Register with the Clean Energy Regulator by 31 August after the year a threshold is first met",
                "Report greenhouse gas emissions, energy production and energy consumption by 31 October each year",
            ],
            penalties="Civil penalties under the National Greenhouse and Energy Reporting Act 2007 (ss12, 19)",
            standards=["NGER Act 2007"],
            description="Annual emissions and energy reporting by large Australian emitters and energy users",
            resource_link="https://cer.gov.au/schemes/national-greenhouse-and-energy-reporting-scheme/register-nger-reporter",
            legal_status="binding",
            date_type="annual_report_deadline",
            scope_note=(
                "Applies to controlling corporations with a facility at 25 kt "
                "CO2-e or more, or 100 TJ or more of energy produced or used; "
                "or a corporate group at 50 kt CO2-e or more, or 200 TJ or "
                "more. The date shown is the report for the year ending 30 "
                "June 2027; the deadline is 31 October every year."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "a facility at 25 kt CO2-e or 100 TJ, or a corporate "
                    "group at 50 kt CO2-e or 200 TJ, in the reporting year"),
                "citation": "NGER Act 2007 s13; Clean Energy Regulator registration guideline",
            },
        ),

        # ─── Canada ───────────────────────────────────────────────────────
        Regulation(
            id="canada-ghgrp-2026",
            name="Canada Greenhouse Gas Reporting Program (GHGRP) — 2026 data",
            jurisdiction=Jurisdiction.CANADA,
            sector=None,
            effective_date=datetime(2026, 1, 1),
            reporting_deadline=datetime(2027, 6, 1),
            requirements=[
                "Report facility greenhouse gas emissions for 2026 to Environment and Climate Change Canada",
                "Tell the Minister by the same date if a facility that reported before no longer meets the criteria",
            ],
            penalties="Canadian Environmental Protection Act, 1999 enforcement provisions apply",
            standards=["GHGRP", "CEPA 1999 s46"],
            description="Annual emissions reporting by Canadian facilities at or over 10,000 tonnes of CO2 equivalent",
            resource_link="https://www.canada.ca/en/environment-climate-change/services/climate-change/greenhouse-gas-emissions/facility-reporting/reporting.html",
            legal_status="binding",
            date_type="annual_report_deadline",
            scope_note=(
                "Applies to operators of facilities that emit 10,000 tonnes "
                "CO2 equivalent or more in the year, and to facilities that "
                "capture, transport, inject, use or store CO2. The notice for "
                "2027 and 2028 data was published on 28 November 2026. "
                "Provincial programs have their own rules."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "a Canadian facility emitting 10,000 tonnes CO2 "
                    "equivalent or more in 2026, or handling captured CO2"),
                "citation": "CEPA 1999 s46(1) notice, Canada Gazette Part I, 6 December 2025",
            },
        ),
        Regulation(
            id="canada-osfi-b15",
            name="Canada OSFI Guideline B-15 — Climate Risk Management",
            jurisdiction=Jurisdiction.CANADA,
            sector=Sector.FINANCIAL_SERVICES,
            effective_date=datetime(2024, 10, 1),
            reporting_deadline=None,
            requirements=[
                "Publish climate-related financial disclosures within 180 days of fiscal year end",
                "Disclose governance, risk management, climate risk metrics, and Scope 1 and location-based Scope 2 emissions",
                "Disclose Scope 3 emissions, including financed and insurance emissions, from fiscal 2028",
                "Integrate climate risk into governance and risk management",
            ],
            penalties="OSFI supervisory action; the guideline sets supervisory expectations rather than statutory penalties",
            standards=["OSFI B-15", "CSDS 2", "ISSB S2"],
            description="Climate risk and disclosure expectations for federally regulated banks and insurers in Canada",
            resource_link="https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/climate-risk-management",
            legal_status="binding_supervisory_guideline",
            date_type="none",
            scope_note=(
                "Applies to federally regulated financial institutions other "
                "than foreign bank branches, with limits for foreign insurance "
                "branches; subsidiaries that report consolidated results to "
                "OSFI are outside the disclosure chapter. Most disclosures "
                "began with fiscal 2024 for the six domestic systemically "
                "important banks and the Canadian internationally active "
                "insurers, and fiscal 2025 for the rest. Transition plan, "
                "scenario resilience and assets-under-management disclosures "
                "have no date yet."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "a federally regulated financial institution in Canada, "
                    "other than a foreign bank branch"),
                "citation": "OSFI Guideline B-15, Annex 2-2",
            },
        ),
        Regulation(
            id="canada-csa-climate-disclosure",
            name="Canada CSA climate disclosure rule for listed companies — paused",
            jurisdiction=Jurisdiction.CANADA,
            sector=None,
            effective_date=datetime(2025, 4, 23),
            reporting_deadline=None,
            requirements=[
                "No climate-specific rule is in force for listed companies",
                "Material climate-related risks must still be disclosed under existing securities law",
            ],
            penalties="None for the paused proposal; existing continuous disclosure rules are enforced",
            standards=["CSA", "NI 51-107 (proposed)"],
            description="Canada's securities regulators paused a mandatory climate disclosure rule on 23 April 2025 and have set no date to resume",
            resource_link="https://www.securities-administrators.ca/news/csa-updates-market-on-approach-to-climate-related-and-diversity-related-disclosure-projects/",
            legal_status="proposal_paused",
            date_type="none",
            scope_note=(
                "Not a current obligation. The date shown is the day the "
                "pause was announced. The CSA expects to revisit the project "
                "in future years and says issuers will get advance notice."
            ),
            source_verified_on=CHECKED,
        ),
        Regulation(
            id="canada-cssb-standards",
            name="Canadian Sustainability Disclosure Standards (CSDS 1 and CSDS 2)",
            jurisdiction=Jurisdiction.CANADA,
            sector=None,
            effective_date=datetime(2025, 1, 1),
            reporting_deadline=None,
            requirements=[
                "CSDS 1: general sustainability-related financial disclosures",
                "CSDS 2: climate-related disclosures, including Scope 1, Scope 2 and Scope 3 emissions",
            ],
            penalties="No legal penalty: voluntary unless a regulator adopts them",
            standards=["CSDS 1", "CSDS 2", "ISSB S1", "ISSB S2"],
            description="Canada's version of the ISSB standards, voluntary for annual periods beginning on or after 1 January 2025",
            resource_link="https://www.frascanada.ca/en/sustainability/effective-dates",
            legal_status="voluntary_framework",
            date_type="none",
            scope_note=(
                "Voluntary. The Canadian Securities Administrators call them "
                "a voluntary framework and encourage issuers to use them."
            ),
            source_verified_on=CHECKED,
        ),

        # ─── Japan ────────────────────────────────────────────────────────
        Regulation(
            id="japan-ssbj-3-trillion",
            name="Japan SSBJ reporting, ¥3 trillion group — Prime Market companies",
            jurisdiction=Jurisdiction.JAPAN,
            sector=None,
            effective_date=datetime(2026, 2, 20),
            reporting_deadline=datetime(2027, 6, 30),
            requirements=[
                "Report under the SSBJ standards in the annual securities report",
                "Climate disclosures including Scope 1, Scope 2 and Scope 3 emissions",
                "Governance, strategy, risk management, metrics and targets",
            ],
            penalties="Financial Instruments and Exchange Act rules on securities reports apply",
            standards=["SSBJ", "ISSB S1", "ISSB S2"],
            description="First mandatory SSBJ reports, for fiscal years ending on or after 31 March 2027",
            resource_link="https://www.fsa.go.jp/news/r7/shouken/20260220/20260220.html",
            legal_status="binding",
            date_type="securities_report_deadline_for_31_march_2027_year_end",
            scope_note=(
                "Applies to Tokyo Stock Exchange Prime Market companies whose "
                "market capitalisation averaged ¥3 trillion or more over five "
                "fiscal year ends. Securities reports are due within 3 months "
                "of year end; the date shown assumes a 31 March 2027 year "
                "end. In the first two years the SSBJ content may follow in "
                "an amended report due with the next half-year report."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "listed on the Tokyo Stock Exchange Prime Market with a "
                    "five-year average market capitalisation of ¥3 trillion "
                    "or more"),
                "citation": "Cabinet Office Ordinance No. 5 of 2026, promulgated 20 February 2026",
            },
        ),
        Regulation(
            id="japan-ssbj-1-trillion",
            name="Japan SSBJ reporting, ¥1 trillion group — Prime Market companies",
            jurisdiction=Jurisdiction.JAPAN,
            sector=None,
            effective_date=datetime(2026, 2, 20),
            reporting_deadline=datetime(2028, 6, 30),
            requirements=[
                "Report under the SSBJ standards in the annual securities report",
                "Climate disclosures including Scope 1, Scope 2 and Scope 3 emissions",
                "Governance, strategy, risk management, metrics and targets",
            ],
            penalties="Financial Instruments and Exchange Act rules on securities reports apply",
            standards=["SSBJ", "ISSB S1", "ISSB S2"],
            description="Mandatory SSBJ reports for the next group, for fiscal years ending on or after 31 March 2028",
            resource_link="https://www.fsa.go.jp/news/r7/shouken/20260220/20260220.html",
            legal_status="binding",
            date_type="securities_report_deadline_for_31_march_2028_year_end",
            scope_note=(
                "Applies to Tokyo Stock Exchange Prime Market companies whose "
                "market capitalisation averaged ¥1 trillion or more over five "
                "fiscal year ends. The date shown assumes a 31 March 2028 "
                "year end. The FSA plans the ¥500 billion to ¥1 trillion "
                "group from fiscal years ending March 2029; smaller companies "
                "are still under review."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "listed on the Tokyo Stock Exchange Prime Market with a "
                    "five-year average market capitalisation of ¥1 trillion "
                    "or more"),
                "citation": "Cabinet Office Ordinance No. 5 of 2026, promulgated 20 February 2026",
            },
        ),
        Regulation(
            id="japan-gx-ets",
            name="Japan emissions trading system (GX-ETS)",
            jurisdiction=Jurisdiction.JAPAN,
            sector=None,
            effective_date=datetime(2026, 4, 1),
            reporting_deadline=datetime(2027, 9, 30),
            requirements=[
                "File average annual emissions and a transition plan by 30 September each year",
                "Report verified direct CO2 emissions for fiscal 2026 by 30 September 2027",
                "Hold allowances equal to fiscal 2026 emissions on 31 January 2028",
            ],
            penalties="A charge applies to any shortfall in allowances",
            standards=["GX Promotion Act", "GX-ETS"],
            description="Mandatory emissions trading for Japan's largest direct CO2 emitters from fiscal 2026",
            resource_link="https://www.meti.go.jp/policy/energy_environment/global_warming/ets_setup.pdf",
            legal_status="binding",
            date_type="emissions_report_and_target_filing_deadline",
            scope_note=(
                "Applies to each business, counted separately from its "
                "subsidiaries, whose direct CO2 emissions averaged 100,000 "
                "tonnes or more a year over the last three fiscal years. "
                "Emission targets for fiscal 2026 are filed by 30 September "
                "2027 under a first-year rule."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "direct CO2 emissions in Japan averaging 100,000 tonnes "
                    "or more a year over the last three fiscal years"),
                "citation": "GX Promotion Act; METI ETS set-up manual, 1 June 2026",
            },
        ),
        Regulation(
            id="japan-ghg-reporting",
            name="Japan mandatory greenhouse gas accounting and reporting system",
            jurisdiction=Jurisdiction.JAPAN,
            sector=None,
            effective_date=datetime(2006, 4, 1),
            reporting_deadline=datetime(2027, 7, 31),
            requirements=[
                "Calculate and report greenhouse gas emissions to the national government every year",
            ],
            penalties="Fine of up to ¥200,000 for not reporting or for a false report",
            standards=["Act on Promotion of Global Warming Countermeasures"],
            description="Annual emissions reporting by large energy users and emitters in Japan",
            resource_link="https://policies.env.go.jp/earth/ghg-santeikohyo/about.html",
            legal_status="binding",
            date_type="annual_report_deadline",
            scope_note=(
                "Applies to businesses whose sites together use 1,500 "
                "kilolitres or more of crude oil equivalent a year, or that "
                "emit 3,000 tonnes CO2 equivalent or more of another "
                "greenhouse gas and have 21 or more employees. The deadline "
                "is the end of July every year; designated transport "
                "companies report by the end of June."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "energy use in Japan of 1,500 kilolitres crude oil "
                    "equivalent a year or more, or 3,000 tonnes CO2 "
                    "equivalent of another gas with 21 or more employees"),
                "citation": "Act on Promotion of Global Warming Countermeasures; Ministry of the Environment system overview",
            },
        ),

        # ─── Singapore ────────────────────────────────────────────────────
        Regulation(
            id="singapore-sgx-climate",
            name="Singapore climate reporting for SGX-listed companies",
            jurisdiction=Jurisdiction.SINGAPORE,
            sector=None,
            effective_date=datetime(2025, 1, 1),
            reporting_deadline=None,
            requirements=[
                "Report Scope 1 and Scope 2 emissions for financial years starting on or after 1 January 2025",
                "Issue a sustainability report every year with the annual report",
                "Straits Times Index companies: other ISSB-based disclosures from FY2025 and Scope 3 emissions from FY2026",
                "Other companies: remaining ISSB-based disclosures from FY2028 or FY2030, by market value",
            ],
            penalties="SGX listing rule enforcement",
            standards=["SGX Rule 711A", "SGX Rule 711B", "ISSB S2"],
            description="Listing rule on climate disclosures for every company listed in Singapore, phased by size",
            resource_link="https://www.acra.gov.sg/regulations/sustainability-reporting/requirements-timeline/",
            legal_status="binding_listing_rule",
            date_type="none",
            scope_note=(
                "Applies to all SGX-listed issuers. Companies outside the "
                "Straits Times Index with a market value of S$1 billion or "
                "more on 30 June 2025 add the remaining ISSB-based "
                "disclosures from FY2028, and the rest from FY2030; Scope 3 "
                "stays voluntary for them. Limited assurance of Scope 1 and 2 "
                "starts in FY2029. The report is due with the annual report, "
                "or within 5 months of year end if it is externally assured."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": "listed on the Singapore Exchange",
                "citation": "SGX Mainboard Rules 711A and 711B; Practice Note 7.6 (1 January 2026)",
            },
        ),
        Regulation(
            id="singapore-large-nonlisted-climate",
            name="Singapore climate reporting for large non-listed companies — from FY2030",
            jurisdiction=Jurisdiction.SINGAPORE,
            sector=None,
            effective_date=datetime(2030, 1, 1),
            reporting_deadline=None,
            requirements=[
                "ISSB-based climate disclosures, including Scope 1 and Scope 2 emissions, from FY2030",
                "Limited assurance of Scope 1 and Scope 2 emissions from FY2032",
            ],
            penalties="Not stated by ACRA yet",
            standards=["ISSB S2", "ACRA"],
            description="Announced climate reporting for Singapore's largest private companies, deferred to financial years starting on or after 1 January 2030",
            resource_link="https://www.acra.gov.sg/regulations/sustainability-reporting/requirements-timeline/",
            legal_status="announced_future_requirement",
            date_type="none",
            scope_note=(
                "Not a current obligation. Will apply to companies with "
                "annual revenue of S$1 billion or more and total assets of "
                "S$500 million or more, unless a parent's public report "
                "already covers them. Scope 3 is voluntary until further "
                "notice."
            ),
            source_verified_on=CHECKED,
        ),
        Regulation(
            id="singapore-carbon-tax",
            name="Singapore carbon tax and emissions reporting (Carbon Pricing Act)",
            jurisdiction=Jurisdiction.SINGAPORE,
            sector=None,
            effective_date=datetime(2019, 1, 1),
            reporting_deadline=datetime(2027, 6, 30),
            requirements=[
                "Submit the 2026 Emissions Report to the National Environment Agency by 30 June 2027",
                "Facilities at 25,000 tonnes CO2 equivalent or more: verified report, approved monitoring plan and carbon tax",
            ],
            penalties="Carbon Pricing Act 2018 penalties apply",
            standards=["Carbon Pricing Act 2018"],
            description="Emissions reporting and a carbon tax of S$45 a tonne for 2026 and 2027 on large facilities in Singapore",
            resource_link="https://www.nea.gov.sg/service-and-information/climate-change/carbon-tax/measuring-reporting-ghg-emissions",
            legal_status="binding",
            date_type="annual_report_deadline",
            scope_note=(
                "Reporting applies to facilities emitting 2,000 tonnes CO2 "
                "equivalent or more a year; the tax applies from 25,000 "
                "tonnes. Eligible international credits can cover up to 5% "
                "of taxable emissions. The government aims for S$50 to S$80 "
                "a tonne by 2030. Emissions Reports are due 30 June every "
                "year."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "a facility in Singapore emitting 2,000 tonnes CO2 "
                    "equivalent or more a year (tax from 25,000 tonnes)"),
                "citation": "Carbon Pricing Act 2018; NEA measurement and reporting requirements",
            },
        ),

        # ─── United Kingdom: listed companies ─────────────────────────────
        Regulation(
            id="uk-fca-srs-2027",
            name="UK Sustainability Reporting Standards for listed companies (FCA PS26/19)",
            jurisdiction=Jurisdiction.UK,
            sector=None,
            effective_date=datetime(2027, 1, 1),
            reporting_deadline=None,
            requirements=[
                "Include UK SRS S2 climate disclosures in the annual financial report, or explain what is missing and why",
                "Scope 1 and Scope 2 emissions, with Scope 3 after an optional one-year relief",
                "UK SRS S1 sustainability disclosures after an optional two-year relief, comply or explain",
                "Say whether the company has a climate transition plan and where it is, or explain why not",
            ],
            penalties="FCA enforcement of the UK Listing Rules",
            standards=["UK SRS S1", "UK SRS S2", "ISSB S2", "TCFD"],
            description="Replaces the FCA's TCFD-based listing rules for accounting periods beginning on or after 1 January 2027, first reported in 2028",
            resource_link="https://www.fca.org.uk/firms/climate-change-sustainable-finance/reporting-requirements",
            legal_status="binding_comply_or_explain",
            date_type="none",
            scope_note=(
                "Applies to five UK listing categories: commercial company "
                "equity shares, international secondary listings, depositary "
                "receipts, non-equity and non-voting equity shares, and "
                "transition equity shares. Investment funds, shell companies "
                "and debt are outside it. The TCFD-based rules still cover "
                "earlier accounting periods."
            ),
            source_verified_on=CHECKED,
            applicability_gate={
                "confirm_scope": (
                    "listed in the UK in one of the FCA's five in-scope "
                    "equity or depositary receipt categories"),
                "citation": "FCA PS26/19 (September 2026); UKLR 6, 14, 15, 16 and 22",
            },
        ),
    ]
    return {rule.id: rule for rule in rules}
