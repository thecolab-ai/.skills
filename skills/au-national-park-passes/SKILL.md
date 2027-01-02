---
name: au-national-park-passes
description: "Look up Australian national park pass fees for Kakadu, Uluṟu-Kata Tjuṯa and Booderee. Returns published prices, seasons, concessions, resident rules and entry conditions. No eligibility decisions, booking or camping rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Parks Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://kakadu.gov.au/plan/passes/"
  thecolab.allowed_domains: "kakadu.gov.au,uluru.gov.au,booderee.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Parks Australia entry passes

From this directory choose [Kakadu](https://kakadu.gov.au/plan/passes/),
[Uluṟu-Kata Tjuṯa](https://uluru.gov.au/plan/buy-your-pass/) or
[Booderee](https://booderee.gov.au/plan/park-passes-permits/).

~~~bash
python3 scripts/cli.py kakadu
python3 scripts/cli.py uluru --json
python3 scripts/cli.py booderee --json
~~~

Give the AUD amounts, units, conditions, source URL and UTC retrieval.
Report separate notices with their printed dates. Never apply a discount
outside its printed period or infer eligibility, live access or final cost.

- For Kakadu keep both seasonal columns, seven-day duration, age bands,
  concession wording, school and resident rules. A notice for July to
  October 2026 may still appear after that period.
- At Uluṟu keep adult prices separate from the NT resident vehicle pass
  and commercial discount. A null period means none printed. These two NT
  parks use Australia/Darwin time (ACST) and have separate passes.
- Booderee prices are for vehicles including motorcycles. Keep the one-day
  concession, walking, cycling and boat exceptions. A closure notice may
  conflict with general purchase instructions. Station access is unknown.
  Dates are in Australia/Sydney time (AEST or AEDT).

Each lookup reads one table. Total counts price or discount entries.
Disclose partial results and the skipped labels. The page modification
timestamp in JSON latest_data may be years old. Fee effective dates and
current checkout rates are unknown. No purchases, camping prices or
state park passes.

© Parks Australia (Commonwealth of Australia), per each linked page footer.
No open licence or commercial reuse grant identified on these pages.
Check permission before reuse. See [source notes](references/source-notes.md).
