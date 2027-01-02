---
name: nz-cardrona-season-passes
description: "Check New Zealand winter season pass prices at Cardrona and Treble Cone by pass, release and age or student category. Includes mountain coverage, blackout dates and tentative season dates. No day tickets, availability or checkout."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "cardrona"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cardrona and Treble Cone"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://cardrona-treblecone.com/passes/season-passes"
  thecolab.allowed_domains: "cardrona-treblecone.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cardrona and Treble Cone winter season passes

Read the [season pass comparison and pricing tabs](https://cardrona-treblecone.com/passes/season-passes)
with Python 3.10+ from the repository root.

```bash
python3 skills/nz-cardrona-season-passes/scripts/cli.py unlimited
python3 skills/nz-cardrona-season-passes/scripts/cli.py saver --json
python3 skills/nz-cardrona-season-passes/scripts/cli.py "Unlimited Pass" --release 2 --category student --json
```

Choose Unlimited or Saver, optionally followed by Pass or Season Pass.
Use `--release` with 1 to 4 or a label such as "Drop Two". Use `--category`
with adult, child, student or senior to narrow the price fields. Filters
ignore case, accents, quotes and dash styles. Without filters all verified
releases and prices for the chosen pass are shown. Report `skipped_count`
and `skipped` for partial data. A requested unreadable release exits 6.

Keep the comparison's payment plan with `payment_plan_details`. Instalments
vary by purchase date. If the schedule is missing or conflicts with the
summary, flag the uncertainty before quoting any payment count or deadline.

Include winter, mountains, blackout dates, release, label, deadline if
shown, category, price in NZD including GST, source links and UTC retrieval
time. Report dates as tentative and local to Pacific/Auckland. Each release
includes its own edit time. Sold out and future tiers remain listed. N/A
and NA are unavailable amounts. Never turn a sale button into confirmed
availability. No checkout, booking, eligibility or savings calculation.

Keep the FAQ and age terms with prices. Students have separate sale timing.
The FAQ and terms use different wording at ages 65 and 75. At verification
the Saver comparison and pricing tab disagreed about savings. Avoid quoting
a discount. See [source notes](references/source-notes.md).

[Operator terms](https://cardrona-treblecone.com/terms-conditions) say
prices include GST and may change before booking. Proof of age or study
may be required. Commercial filming requires consent. The website claims
copyright for Cardrona and Treble Cone. No open licence was identified.
