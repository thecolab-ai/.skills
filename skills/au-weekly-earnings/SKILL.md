---
name: au-weekly-earnings
description: "Australian average weekly ordinary time earnings for full-time adults by state or industry and sex. Look up original ABS estimates in AUD per week, including national figures. Separate state and industry tables, no cross-tabulation, medians or individual salary estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/labour/earnings-and-working-conditions/average-weekly-earnings-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABS average weekly earnings

Look up original average weekly ordinary time earnings for full-time adults.
Run from the library root with Python 3.10+.

```bash
python3 skills/au-weekly-earnings/scripts/cli.py industry --match mining --json
python3 skills/au-weekly-earnings/scripts/cli.py state --match WA
python3 skills/au-weekly-earnings/scripts/cli.py state --json
```

- Use `industry` for a national industry breakdown. Match a case-insensitive
  substring of the published name. Use `state` for all industries in a state
  or territory. Match an exact code (NSW, VIC, QLD, SA, WA, TAS, NT, ACT, AU).
  Omit the filter for the whole table including the national row. Each table
  fits one page. Report `returned` out of `total`, including any aggregate.
- Quote persons, males or females as labelled, in AUD per week (decimal strings).
  These are original averages. Avoid interpreting them as medians, total earnings,
  hourly rates or pay for comparable work. The two tables cannot answer questions
  about a specific industry in a specific state.
- Give the reference month (`latest_data`), release date and source. If
  `release_due` is true in Australia/Sydney, flag possible staleness.
  Retrieval time is UTC. See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output normalises names and numbers.
