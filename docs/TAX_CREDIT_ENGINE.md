# Viridis Tax Credit Engine

A read-only tool that estimates US federal clean-energy tax credits for commercial
projects and factories, checks each rule and links to official sources. No account or
key is needed.

Server: `https://mcp.viridisconservation.com/directory/taxcredit-engine/mcp` (Streamable HTTP)

## Credits covered

| Credit | For |
|---|---|
| 48E | Investment in clean electricity and storage |
| 45Y | Clean electricity produced, per kWh |
| 45Q | Carbon capture |
| 45V | Clean hydrogen |
| 45X | Making clean-energy parts |

## Try asking

- What facts do I need to estimate a 48E credit for a battery storage project?
- Estimate the 48E credit for a 5 MW solar project with 8 million dollars invested.
- When does the 48E credit end for new solar projects?

## Tools

| Tool | What it returns |
|---|---|
| `get_rule_pack` | One credit's rates, dates, every fact an estimate needs, and official sources |
| `calculate_tax_credit` | Eligible, ineligible or indeterminate, the estimated amount and each rule checked |
| `verify_tax_credit_result` | Whether an earlier result is unchanged and used the current rules |
| `list_rule_packs` | The credits covered and when the rules were last checked |
| `describe_agent` | Version and limits |

A missing fact is named, never guessed. The rules are fixed and no AI model is used. The
code is in [`taxcredit-engine-agent`](../taxcredit-engine-agent/).

## Limits

- Estimates to discuss with a tax adviser. Not tax advice and not a filing.
- Rules last checked on December 24, 2026. The law can change.
- Does not cover home energy credits, state incentives or credit transfers. 45Y
  estimates leave out the energy community and domestic content increases.
- 10 estimates a day and 100 a month per caller. Looking up rules and checking a result
  do not count.

Questions: justin@viridisconservation.com ·
[Privacy](https://mcp.viridisconservation.com/privacy)
