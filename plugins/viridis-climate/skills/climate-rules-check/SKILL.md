---
name: climate-rules-check
description: Find which climate and sustainability disclosure rules may apply to a company, when they start and what they ask for. Use when someone asks about SB 253, SB 261, CSRD, the SEC climate rule, ISSB or TNFD, a climate reporting deadline, or whether their company has to report emissions.
---

# Which climate rules may apply

1. Ask where the company operates and what sector it is in. For a question about one company, ask for its revenue in each of its last two completed years.
2. Call `scan_regulations` on the climate-rules server, once for each place. Use `california` for the US state; `ca` means Canada.
3. For one company, call `assess_compliance` with the facts the person gave. Do not fill in a missing fact. If a rule comes back as unconfirmed, say which fact or test would settle it.
4. For what is coming up, call `monitor_changes` with the number of days ahead, up to 365.
5. Show a short table: rule, legal status, next date, who it covers, official source. Keep binding rules apart from voluntary, paused, stayed or blocked ones.
6. If a rule asks for emissions figures and the person has energy or fuel records, offer the carbon-footprint-report skill.
7. Say this is a first screening with sources, not legal advice, and that dates should be confirmed at the official source.
