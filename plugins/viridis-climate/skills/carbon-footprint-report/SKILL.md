---
name: carbon-footprint-report
description: Turn a company's energy, fuel, travel and waste records into a Scope 1, 2 and 3 carbon footprint and a cited draft climate report. Use when someone has bills or activity data and needs emissions totals or a California SB 253, ESRS E1 or IFRS S2 draft.
---

# Carbon footprint to draft report

1. Collect one line per activity: what it is, the quantity, the unit, the region and the year. Ask for anything missing. Do not fill gaps with typical values.
2. If the right activity type or region is unclear, call `list_factor_packs` on the carbon-footprint server.
3. Call `calculate_inventory`. Show the total for each scope and the emission factor and source for each line. If a line comes back indeterminate, say why and what would fix it.
4. If a report is wanted, call `get_framework` on the climate-report server for the format (`ca-sb253`, ESRS E1, IFRS S2 and others) and ask for the facts it lists.
5. Call `compile_disclosure` with those facts, and pass the `data` object from step 3 as `ghg_result`.
6. Give the draft with its list of gaps. Say it is a draft for professional review, not a filing.
