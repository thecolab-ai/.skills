---
name: au-rent-assistance
description: "Look up Australian Commonwealth Rent Assistance fortnightly rent thresholds and maximums for singles, sharers, couples and families with children. Published income support, ABSTUDY and Family Tax Benefit tables only. No eligibility or personal payment calculation."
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/how-much-rent-assistance-you-can-get?context=22206"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Commonwealth Rent Assistance rates

From this directory use Python 3.10+ with time zone data. One public
GET per lookup, no login or cache. Leave at least 10 seconds between
requests to Services Australia as specified by robots.txt.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --schedule ftb
```

Omit `--schedule` for both tables. Use `support` for income support
payments and ABSTUDY, or `ftb` for Family Tax Benefit. Both accept
`--json`. Keep the full situation text, especially combined couple
rates, separation circumstances and number of children.

All amounts are AUD per fortnight. Rent must be **more than**
`rent_more_than`. The table gives a separate rent threshold of **at
least** `rent_at_least_for_maximum` for the `maximum_payment`.
Special rules apply to single sharers and board and lodging. These
are published limits. Do not decide eligibility or calculate payments.

Cite the [Services Australia page](https://www.servicesaustralia.gov.au/how-much-rent-assistance-you-can-get?context=22206),
its update date (`latest_data`), UTC retrieval time and returned count
out of all readable rows. If `partial`, name skipped rows or tables
and missing situations as unknown. Do not infer a rate from nearby rows.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
