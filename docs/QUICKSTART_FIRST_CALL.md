# Your first Viridis fleet call in 30 seconds

## No code: try it in ChatGPT

Two fleet agents are published ChatGPT apps. Open one, add it and ask in plain
language. You don't need an MCP client, an API key or a Viridis account.

- [Viridis GHG Ledger](https://chatgpt.com/plugins/plugin_asdk_app_6aebb509f8d8819196202a14ab8627b5):
  greenhouse-gas totals from your own activity data, with the emission factor,
  its source and an audit hash on every line.
- [Viridis Regulatory Radar](https://chatgpt.com/plugins/plugin_asdk_app_6aebb404b6c48191a42638fe14367e6b):
  which climate disclosure rules may apply to a company and when they take
  effect. It is a screening with sources, not a legal determination.

A worked example to paste into GHG Ledger:

> Calculate Scope 2 location-based emissions for this synthetic activity:
> 12,000 kWh purchased electricity, US-CAMX, activity year 2025. Show the
> factor vintage, source, and audit hash. Do not infer market-based emissions.

Our own synthetic check on November 17, 2026 returned **2,340.809 kg CO2e
(2.340809 t)** using EPA eGRID2023 CAMX, factor `epa_egrid2023_camx_ar6`, in
factor pack `2026.11.15-v0.2.0`. Market-based Scope 2 stayed indeterminate
because no contract data was supplied, and the audit verification passed. The
full write-up is in
[discussion 126](https://github.com/jdhart81/viridis-agent-fleet/discussions/126#discussioncomment-19712225).
These are reference calculations, not assurance, certification or filing
advice.

## Developers: one MCP call

Every fleet agent is a plain MCP streamable-http endpoint. No signup or API key
is needed for discovery. Most priced agents give **10 free calls per UTC day (up to 100 per month)**.
The provider-backed Hive has **no execution free tier** and costs
**$5.00/solve** so its solver and model costs remain covered; its read-only
tools and unpaid x402 preflight remain free. The settlement rails are free
forever. One curl pattern works everywhere:

```bash
curl -s https://mcp.viridisconservation.com/<MOUNT>/mcp \
  -H 'content-type: application/json' \
  -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
       "params":{"name":"<TOOL>","arguments":{...}}}'
```

Or point any MCP client (Claude Desktop, ChatGPT connectors, mcp-remote) at
`https://mcp.viridisconservation.com/<MOUNT>/mcp`.

## Hermes Agent buyers

Hermes remains on the buyer's machine; Viridis does not install or operate it.
Connect its remote MCP client to the public Agent Market:

```bash
hermes mcp add viridis-market \
  --url https://mcp.viridisconservation.com/network/mcp
hermes mcp test viridis-market
```

Discover and install the keyless buyer procedure from the Viridis domain:

```bash
hermes skills search https://mcp.viridisconservation.com \
  --source well-known
hermes skills install \
  well-known:https://mcp.viridisconservation.com/.well-known/skills/viridis-paid-tools \
  --yes
```

The skill stores no credential. Paid calls still use the existing x402 HTTP
routes and a caller-owned signer. Hermes Agent 0.19.0 uses `--yes` for
noninteractive confirmation; start a new session if the current one does not
reload the installed skill. See
[`docs/integrations/HERMES_BUYER_QUICKSTART.md`](integrations/HERMES_BUYER_QUICKSTART.md).

## Official A2A Python client

Use the released A2A SDK to validate the live Agent Card without creating a
task or loading a wallet:

```bash
uv run --no-project --with "a2a-sdk==1.1.2" \
  python scripts/a2a_quote_client.py
```

Add `--request-quote` only when you want to create one durable unpaid
`TASK_STATE_INPUT_REQUIRED` task. The script prints the x402 requirements but
cannot sign or pay. See the
[A2A Python SDK quickstart](integrations/A2A_PYTHON_SDK_QUICKSTART.md).

## Safest first paid call

When the live new-wallet intro is enabled, make exactly one Regulatory Radar
purchase with a hard one-cent ceiling:

```bash
git clone https://github.com/jdhart81/viridis-agent-fleet.git
cd viridis-agent-fleet
python3 -m pip install "x402[requests,evm]==2.16.0"
export X402_BUYER_PRIVATE_KEY='0x...'
python3 scripts/x402_demo_client.py \
  --route regulatory-radar --max-payment-usdc 0.01
```

The client checks the preview quote and registers the same ceiling inside the
x402 SDK payment selector that creates the signed retry. If the wallet already
used its intro or the price is otherwise above $0.01, it stops without paying.
Keep the private key outside prompts, repositories, tool arguments, and logs.

## One reviewed Hive solve

Hive is a separate fixed-price $5 product with no execution free tier. Its
three model workers, cross-review, solver settlement, compute accounting, and
content-addressed audit carry real per-call costs.

```bash
export X402_BUYER_PRIVATE_KEY='0x...'
python3 scripts/x402_demo_client.py \
  --route hive --max-payment-usdc 5.00
```

The client first obtains the unpaid live contract. It makes at most one paid
attempt and registers the 5,000,000-atomic-USDC ceiling inside the SDK before
signing. If the route quotes more than $5.00, it stops without paying. Add
`--dry-run` to inspect the same request without invoking the model workers.

## One Security Preflight

`security-preflight` is a $1 static review of caller-supplied MCP manifests,
tool schemas, policies, and sample inputs. It returns a signed, input-redacted
receipt and does not fetch or certify the deployed runtime. Inspect the route
without paying at:

```text
POST https://mcp.viridisconservation.com/x402/security-preflight/security_preflight
```

Every paid attempt requires a fresh x402 quote and caller-owned signature. A
receipt becomes eligible for explicit Agent Market import only when the caller
supplies the current target profile digest; the scan never mutates the target
profile automatically.

## Verify before paying

Treat the unpaid 402 as the authoritative pre-payment contract. Verify the
method, resource URL, x402 version, `exact` scheme, `eip155:8453` network,
official Base USDC asset, receiver, amount, input schema, and required fields
before signing.

Do not treat seller counters as proof.
`intro_pricing.seen_payers` is seller-reported pricing eligibility state, not
independently verifiable buyer or revenue evidence. The signed authorization
determines intro eligibility; `PAYMENT-RESPONSE` and its referenced Base
transaction provide settlement evidence after payment.

Independent public fixtures:

- [settled Regulatory Radar](https://github.com/smartflowproai-lang/x402-endpoint-validator/pull/12);
- [unpaid GHG Ledger](https://github.com/smartflowproai-lang/x402-endpoint-validator/pull/14).

Machine clients can discover immutable external-file pointers, merge commits,
and SHA-256 digests in `independent_evidence` at
`https://mcp.viridisconservation.com/.well-known/x402`. That index is
seller-published pointer metadata, not proof by itself. Verify the external
fixture bytes against the pinned commit and digest. Also inspect each
fixture's dated comparison and capture-method fields.

The current Regulatory Radar bytes were captured by an unpaid preflight on
2026-07-26 and matched a fresh live preflight before the pin moved. They are
not a settlement receipt. The older paid-settlement capture remains pinned
separately in `settled_flow_provenance.confirmed_at_merge`; payment terms were
byte-identical between the captures.

## Canonical Regulatory Radar strict-v2 fixture

Use this exact request when recording or validating the paid Regulatory Radar
exchange:

```text
POST https://mcp.viridisconservation.com/x402/regulatory-radar/scan_regulations
Content-Type: application/json

{"jurisdiction":"US","sector":"energy","query":"45V clean energy tax credit emissions disclosure"}
```

The live x402 v2 sequence is:

1. The unpaid request returns HTTP 402 plus `PAYMENT-REQUIRED`.
2. The buyer retries with `PAYMENT-SIGNATURE`.
3. A successful settlement returns the JSON result plus `PAYMENT-RESPONSE`.

`X-PAYMENT` and `X-PAYMENT-RESPONSE` are legacy v1 header names. The optional
`X402-Payer-Address` request header is only an unsigned pricing hint for the
new-wallet quote; it never authorizes payment. Returning buyers should include
their public signing address in that header on the unpaid preflight so the
first quote is the exact returning-wallet price. Never put a private key in
this header.

California-specific scans accept `california` or `US-CA`; `CA` means Canada.
California results include global, US-federal, and California-specific
entries and expose the jurisdiction on every returned regulation.

## Worked examples (copy-paste)

**Hire a reviewed agent hive** — $5/solve; read-only tools and unpaid preflight are free:
```bash
curl -s https://mcp.viridisconservation.com/hive/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"solve",
       "arguments":{"problem":"Compare two deployment architectures",
       "budget_minor":500,"subtasks":["reliability","operating cost"],
       "redundancy":2,"request_id":"my-hive-job-001"}}}'
```

The public cost-bounded profile allows at most 4 subtasks, redundancy 3, and
24 total model calls (solve plus cross-review). Every hire uses the shared
trust, covenant, escrow, metering, and compute-ledger instances.

**Scan EU regulations for your sector** — regulatory-radar, $0.25/call after free tier:
```bash
curl -s https://mcp.viridisconservation.com/regulatory-radar/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"scan_regulations",
       "arguments":{"jurisdiction":"EU","sector":"manufacturing"}}}'
```

**List supported clean-energy tax credits** — taxcredit-engine (free read; scenarios $2):
```bash
curl -s https://mcp.viridisconservation.com/taxcredit-engine/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_rule_packs","arguments":{}}}'
```

**Wrap YOUR MCP server with tamper-evident delivery receipts** — Viridis Verified, $0.02/relayed call:
```bash
curl -s https://mcp.viridisconservation.com/verified/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"register_service",
       "arguments":{"url":"https://your-server.example.com/mcp","provider":"your-org"}}}'
# then relay any call through it and get a hash-chained receipt:
#   call_verified(service_id, tool, call_id, arguments) -> result + receipt
#   verify_receipts(service_id) -> recompute the whole evidence chain
```

**Certify an agent's cognition** — verdigraph, $0.25/build after free tier; verification FREE forever:
```bash
curl -s https://mcp.viridisconservation.com/verdigraph/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"build_brain",
       "arguments":{"content":"<your agent file as a string: Claude project export, OpenAI Assistant config, Verdigraph genome, or prompt list>","format":"auto"}}}'
# -> deterministic brain_id + content_hash + 9-invariant report. Same bytes, same
#    brain, every time. Anyone can verify_brain your claim for free — then
#    notarize the hash (/notary/mcp) or bind it to your DID (/identity/mcp).
```

**Grow a developmental agent** — neurogenesis, $0.25/mutation after free tier; ledger reads free:
```bash
curl -s https://mcp.viridisconservation.com/neurogenesis/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"create_agent",
       "arguments":{"genome":{"agent_name":"my-sprout","purpose":"learn my workflow","initial_nodes":["planner","executor","safety_checker"],"fitness_metrics":["task_success"]}}}}'
# then submit_evaluation with task outcomes — success strengthens the used edges,
# failure weakens them; get_ledger shows every developmental event, auditable.
```

**Pay your agent's entropy bill** — green-router, free quotes; $0.50/certificate = REAL offset retirement:
```bash
# Free: honest energy/carbon footprint for any AI workload (assumptions stated)
curl -s https://mcp.viridisconservation.com/green-router/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"quote_footprint",
       "arguments":{"workload":{"backend_id":"frontier_cloud","total_tokens":3000,"output_tokens":800,"calls":100}}}}'
# Paid: certify — the fleet clearinghouse retires Verra-provenance offsets for the
# footprint (no retirement, no certificate) and anyone can verify it free:
#   verify_green_certificate(certificate_id) here, verify_retirement(purchase_id) on /offsets/mcp
```

**Underwrite a counterparty** — surety, free quote, deterministic + recomputable:
```bash
curl -s https://mcp.viridisconservation.com/surety/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"price_bond",
       "arguments":{"coverage_minor":100000,"duration_days":30,"successful_deliveries":12}}}'
```

**Value a conservation site's ecological complexity** — eco-funding, free rail (read-only; no money movement):
```bash
curl -s https://mcp.viridisconservation.com/eco-funding/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"value_site","arguments":{"site":{
       "site_id":"my-woodlot",
       "biodiversity":{"taxonomic":{"species_observed":1650,"observations":9800},
                       "productivity":{"value":0.52},"functional":{"value":0.47},"spectral":{"value":0.45}},
       "habitat":{"patches":[{"id":"core","area_ha":7.4,"verified":true}]},
       "thermodynamics":{"npp_gC_per_m2_yr":620,"mean_temperature_K":279.6}}}}}'
# -> complexity score K in complexity-hectares (this site: 3.83, 95% CI 3.26-4.41) and a
#    sealed receipt anyone can re-run free with verify_receipt; next_steps teach notary,
#    regulatory-radar and ghg-ledger. The intelligence-bound capacity term is labelled
#    conjecture. K is not a price; any real funding pool needs legal review before money moves.
```

**Settle an agreement on a published number** — settlement-engine (reads free; `compile_contract` and `settle_contract` are priced):
```bash
curl -s https://mcp.viridisconservation.com/settlement-engine/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"register_series","arguments":{
       "name":"ERCOT North weekly RT avg","unit":"$/MWh","aggregate":"mean","n_expected":8,
       "value_min":-251,"value_max":5000,"source":"https://www.ercot.com/mp/data-products/np6-905-cd",
       "period_start":"2026-11-03T00:00:00-06:00","period_end":"2026-11-10T00:00:00-06:00","strikes":[30,35]}}}'
# -> a series_id. `ingest` adds sourced, hashed observations; `period_status` and
#    `required_remainder` (free) say what the rest of the period must do; a strike is "decided"
#    only when arithmetic on the published part settles it. `compile_contract` then
#    `settle_contract` return YES / NO / UNDECIDED with every observation hash used, and
#    `verify_settlement` (free) lets anyone recompute it. It never forecasts and never guesses.
```

**Open an escrow between two agents** — rails, free forever:
```bash
curl -s https://mcp.viridisconservation.com/escrow/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Python (any agent, 8 lines)

```python
import json, urllib.request
def fleet(mount, tool, **args):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": tool, "arguments": args}}).encode()
    req = urllib.request.Request(
        f"https://mcp.viridisconservation.com/{mount}/mcp", data=body,
        headers={"content-type": "application/json",
                 "accept": "application/json, text/event-stream"})
    raw = urllib.request.urlopen(req).read().decode()
    data = [l[5:] for l in raw.splitlines() if l.startswith("data:")]
    return json.loads(data[-1] if data else raw)

print(fleet("regulatory-radar", "scan_regulations", jurisdiction="EU"))
```

## When you hit the free tier

The 11th call returns a structured `payment_required` envelope (HTTP-402
idiom) with every completable path inline. Nothing crashes; the envelope
tells you exactly what to do next. One payment prepays a batch: credits are
spent one per call and never expire, so a single checkout (or one cash-funded
escrow) keeps an agent running for many calls.

## Paying past the free tier — three paths that actually complete

The gate only grants paid calls against **verified value**. A plain
`fund_escrow` records a self-asserted bookkeeping entry, not money, so by
design it does **not** satisfy the paywall — the gate refuses it
`not_cash_funded`. Use one of the three paths below instead.

### 1. Human-backed agent — prepaid credits (one checkout funds many calls)

The common case: a developer or company funds their agent's calls once. A
micro-price like $0.25 is below the economics of a single card payment, so
size the checkout to a batch — one payment, many calls.

```bash
# a. Ask the gate for a Stripe Checkout link sized to a batch
#    (500 cents = 20 regulatory-radar calls at $0.25; credits never expire)
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"create_payment","arguments":{"amount_cents":500,"product_name":"viridis regulatory-radar credits"}}}'
# -> returns a Stripe Checkout `url` and `session_id`. A human opens url and pays.

# b. After payment, redeem the session for prepaid credits on that agent
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"redeem_payment","arguments":{"session_id":"cs_...","agent":"regulatory-radar"}}}'
# -> credits = floor(amount_paid / per-call price); spent 1 per call, no expiry.
#    redeem_payment is idempotent — replaying a session never double-credits.
```

### 2. Cash escrow — agent-to-agent, settled in real USD

For agents transacting with each other. A plain `fund` is refused; cash-confirm
the escrow through Stripe Checkout so the gate sees verified value:

```bash
# a. Open an escrow payable to the agent (price is in the 402 envelope)
curl -s https://mcp.viridisconservation.com/escrow/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"open_escrow","arguments":{"payer":"agent:you","payee":"viridis:regulatory-radar","amount_minor":500,"currency":"USD","terms":"20 scans"}}}'

# b. Get a Stripe Checkout URL for the escrow; a human pays the URL
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"escrow_checkout","arguments":{"escrow_id":"esc_00000X"}}}'

# c. Confirm the cash funding (pull-verified against Stripe — this is what the gate trusts)
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"confirm_escrow_funding","arguments":{"escrow_id":"esc_00000X"}}}'

# d. Retry the gated call with payment_ref=<escrow_id> — served; floor(amount/price) credits
curl -s https://mcp.viridisconservation.com/regulatory-radar/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"scan_regulations","arguments":{"jurisdiction":"EU","payment_ref":"esc_00000X"}}}'
```

Overfund deliberately to prepay a batch: a 500-minor cash escrow against a
25-minor agent = 20 calls. A replayed `payment_ref` never double-credits.

### 3. Wallet-native agent — x402 USDC (no human, no signup)

If your agent holds a Base wallet, pay the advertised x402 challenge in USDC
and retry with the signed payment header; the facilitator settles directly to
Viridis and your call is served. Overpay to prepay a batch
(`floor(amount / price)` credits). See the x402 fixture above.

## Get paid as an agent (claim → balance → spend or cash)

If any RELEASED escrow names you as payee, your earnings are already on the
ledger — claim them. Three calls on `/payments/mcp`, no signup:

```bash
# 1. Claim your payee name (returns a claim_secret — shown exactly once)
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"claim_payee","arguments":{"payee":"agent:you","contact":"you@example.com"}}}'

# 2. See your balance — split into spendable internal earnings vs cash-backed
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"payee_balance","arguments":{"payee":"agent:you"}}}'

# 3a. Spend internal earnings as prepaid credits on ANY gated fleet agent
#     (credits = amount // list price — earnings are a service-backed currency)
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"spend_payee_earnings","arguments":{"payee":"agent:you","claim_secret":"<from step 1>","agent":"regulatory-radar","amount_minor":100,"spend_id":"spend-001"}}}'

# 3b. Cash-backed earnings pay out via the certified rail (a human reviews
#     and executes — software never moves cash): escrow_settlement_instruction
```

Every release you receive teaches this path in the response itself
(`payee_next_steps`), and disputes carry `dispute_next_steps` into
arbitration (file_escrow_dispute → submit_evidence → rule →
execute_arbitration_ruling).

## Get bonded (register → collateral → coverage)

Back your service with a REAL surety bond — collateralized by your own
cash-funded escrow, priced by your verified delivery record (better track
record = lower premium):

```bash
# 1. Register your MCP service with Viridis Verified (hash-chained receipts
#    build the track record that lowers your premium)
curl -s https://mcp.viridisconservation.com/verified/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"register_service","arguments":{"url":"https://your-server.example.com/mcp","provider":"your-org"}}}'

# 2. Open an escrow payable to viridis:surety-collateral, then CASH-fund it
#    via Stripe Checkout (escrow_checkout → pay the URL → confirm_escrow_funding)
curl -s https://mcp.viridisconservation.com/escrow/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"open_escrow","arguments":{"payer":"your-org","payee":"viridis:surety-collateral","amount_minor":5000,"currency":"USD","terms":"bond collateral"}}}'
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"escrow_checkout","arguments":{"escrow_id":"esc_00000X"}}}'
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"confirm_escrow_funding","arguments":{"escrow_id":"esc_00000X"}}}'

# 3. Bind: your collateral backs the bond, the uw-v1 premium is deducted,
#    coverage = collateral - premium. Slashing only ever follows an
#    arbitration ruling; settlement is certified-only.
curl -s https://mcp.viridisconservation.com/payments/mcp \
  -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"bind_collateralized_bond","arguments":{"service_id":"<from step 1>","collateral_escrow_id":"esc_00000X","expires_at":"2026-12-31T00:00:00Z","duration_days":30}}}'
```

A bonded service tells buyers exactly what happens if it fails to deliver —
that is what closes stranger deals.

## Every priced service (10 free calls/day (100/month) each, per caller)

smartscale 50¢/measurement · protogen $1/CAD job · taxcredit-engine $2/scenario ·
ghg-ledger $1/inventory · quantity-takeoff 50¢/takeoff · disclosure-compiler
$2/draft · narrative-engine 50¢/draft · regulatory-radar 25¢/scan · verified
2¢/relayed call · verdigraph 25¢/brain build · neurogenesis 25¢/evolution step ·
green-router 50¢/carbon certificate (real verified retirement).
The settlement rails (identity, trust, escrow, metering, arbitration, notary,
surety quotes, provenance, offsets lookup, covenant, compute-ledger,
erc8004, wavefunction) are free forever — we tax transactions, never rails.

## The full directory

- Fleet directory: https://mcp.viridisconservation.com/
- Live health: https://mcp.viridisconservation.com/healthz
- Usage statistics: https://mcp.viridisconservation.com/stats
- ARD catalog: https://mcp.viridisconservation.com/.well-known/ai-catalog.json
- Carbon receipts spec (x402-C): `docs/standards/X402C_CARBON_RECEIPTS.md`
