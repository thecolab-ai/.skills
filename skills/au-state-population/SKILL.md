---
name: au-state-population
description: "Australian state and territory population estimates from the latest ABS release. Look up annual growth, births, deaths, and interstate and overseas migration arrivals, departures and net flows for NSW, Vic, Qld, SA, WA, Tas, NT and ACT. No postcode counts or projections."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/people/population/national-state-and-territory-population/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABS state and territory population

Read the latest [ABS population release](https://www.abs.gov.au/statistics/people/population/national-state-and-territory-population/latest-release)
with Python 3.10+ from the library root. One public request reads all eight
jurisdictions. Use `--state` for one of NSW, VIC, QLD, SA, WA, TAS, NT or ACT.
No login or paging.

```bash
python3 skills/au-state-population/scripts/cli.py annual --state NSW
python3 skills/au-state-population/scripts/cli.py annual --state WA --json
python3 skills/au-state-population/scripts/cli.py annual --json
```

- Quote the state, year ending date, publication date and source. These are
  estimated resident populations at quarter end. All changes and flows cover
  the preceding year. Estimates can be revised.
- Population and annual change in **thousands** and growth in **percent** are
  strings preserving ABS rounding. Births, deaths, natural increase, arrivals,
  departures and net migration are counts of people. Negative net flows
  denote more departures than arrivals.
- `meta.latest_data` is the reference date. `released` and `next_release` are
  calendar dates. If `release_due` is true in Australia/Sydney, flag possible
  stale data. `retrieved_at` is UTC. `returned` counts results and `total`
  counts available jurisdictions. Excludes Other Territories. Do not sum
  these rows for a national total.
- See [source notes](references/source-notes.md) for cross-checks, tests and errors.

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output combines five tables by jurisdiction.
