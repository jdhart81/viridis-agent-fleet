# Viridis Climate Reporting

Work out a carbon footprint, see which climate rules may apply, and draft a cited climate report, from your own records. The numbers come from fixed formulas and dated official data, and every line shows its source.

## What you can ask

- Work out the Scope 2 emissions for 12,000 kWh of US grid electricity in 2023.
- Does California SB 253 apply to a US corporation with $1.5 billion in revenue last year and $1.2 billion the year before?
- Which EU climate and sustainability deadlines are coming up in the next 12 months?
- Turn this inventory into a draft California SB 253 disclosure and list what is missing.

## Install

In Claude Code: `/plugin install viridis-climate --marketplace jdhart81/viridis-agent-fleet`

## What is inside

| Part | What it does |
|---|---|
| `carbon-footprint` server | Scope 1, 2 and 3 emissions from energy, fuel, travel and waste records, with the emission factor and source on every line |
| `climate-rules` server | Climate disclosure rules by place and sector, with dates, legal status and links to official sources |
| `climate-report` server | A cited draft for California SB 253, ESRS E1, IFRS S2, the SEC climate rule and TNFD, with a list of missing facts |
| `carbon-footprint-report` skill | Takes records through to totals and a draft report |
| `climate-rules-check` skill | Takes a place, a sector and a company through to the rules that may apply |

## What it connects to

The plugin runs no code on your computer. It connects to three hosted servers run by Viridis North LLC at mcp.viridisconservation.com. What you ask a tool to work on, such as an activity amount or a company's revenue, is sent to that server to work out the answer. No account or key is needed, and use is free up to a daily and a monthly limit. Privacy: https://mcp.viridisconservation.com/privacy

## Limits

US electricity, fuels, travel and waste and UK grid electricity have built-in emission factors. Anything else comes back as not worked out, never guessed. Results are screenings and drafts for professional review. They are not legal advice, an audit or a filing.

Support: https://github.com/jdhart81/viridis-agent-fleet/issues
