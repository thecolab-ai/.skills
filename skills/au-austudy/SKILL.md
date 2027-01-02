---
name: au-austudy
description: "Read Australian Austudy basic and higher fortnightly maxima, personal income bands and cutoffs including after another payment for students and apprentices. Excludes partner tests, individual calculations and eligibility decisions."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Services Australia"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/how-much-austudy-you-can-get?context=22441"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Austudy

Use Python 3.10+ with time zone data from this directory. Each call reads
one Services Australia page. Follow [robots.txt](https://www.servicesaustralia.gov.au/robots.txt)
and wait at least 10 seconds between requests.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --income
python3 scripts/cli.py --higher --json
python3 scripts/cli.py --income --after-payment --json
```

By default, quote the basic maximum with its situation and start date.
For the [general personal income test](https://www.servicesaustralia.gov.au/income-tests-for-austudy?context=22441),
quote both bands and reductions alongside the cutoff. The table uses gross
personal income excluding child support payments. Income Bank credits can
delay reductions. Extra payments may also reduce. All commands support JSON.

Use `--higher` for the separate **Other rates** table.
Use `--income --after-payment` for the separate personal income table
after another payment. Quote the schedule and conditions from `notice` with these figures.
The two pages describe different conditions. Never infer one schedule
from the other or apply either to an individual.

Give AUD per fortnight, the source link, page revision and UTC retrieval
time. Only the basic table gives a start date. For all other tables,
`latest_data` is null. Partner tests and assets are outside scope.
Do not decide eligibility or calculate payments.
Report any stale or future schedule warning in the notice.
When `partial` is true, report missing situations and skipped rows as unknown.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
