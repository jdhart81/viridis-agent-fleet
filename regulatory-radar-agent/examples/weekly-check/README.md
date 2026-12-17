# Weekly climate-rule check

A copy-paste check that tells a person, once a week, which climate and sustainability disclosure effective dates and deadlines are coming up or just passed for the places they care about, with the official source for each.

It calls Regulatory Radar's free `monitor_changes` tool: no key, no account, nothing to install beyond Python 3. One run per jurisdiction a week is about 4 calls a month, well inside the free tier (10 a day, 20 a month).

## GitHub Actions (recommended)

1. Copy `weekly-climate-rule-check.yml` to `.github/workflows/` and `radar_weekly_check.py` to `.github/` in any repository you own.
2. Edit the `--jurisdiction` and `--sector` arguments on the Check step.
3. Run it once from the Actions tab.

Each run writes a summary to the run page. When an item appears that was not there last week, it opens an issue in that repository so someone sees it.

## Cron or any scheduler

```
python3 radar_weekly_check.py --jurisdiction us --jurisdiction california --sector energy \
    --out radar-weekly.md --state .radar-weekly-state.json
```

Keep the state file between runs so new items are marked **NEW**. The script exits 1 if Radar could not be reached or refused the call, so a failed run never reads as "nothing changed".

Jurisdictions: `eu`, `uk`, `us`, `california`, `ca` (Canada), `au`, `jp`, `sg`, `global`. Sectors (for the shareable brief link): `all`, `agriculture`, `energy`, `forestry`, `fisheries`, `manufacturing`, `financial_services`, `consumer_goods`, `technology`.

## What it sends

The tool name, jurisdiction and window, plus the client name `viridis-radar-weekly-check/1`. Nothing about you or your company.

## Going further

`monitor_changes` lists curated effective dates and deadlines. If you also want to know when the text of an official regulator page changes, `watch_changes` does that with a seat: https://mcp.viridisconservation.com/seats

This is a screening with sources, not a legal determination of whether a company is covered.
