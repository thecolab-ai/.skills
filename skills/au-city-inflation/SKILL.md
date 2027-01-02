---
name: au-city-inflation
description: "Australian capital city inflation from the latest ABS CPI release. Look up monthly and annual all-groups changes, index numbers and annual changes for housing, transport, education, health and other spending groups by city. No suburb figures or price level comparisons."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Inflation by Australian capital city

Use Python 3.10+ from the library root to read the latest [ABS Consumer Price Index, Australia](https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/latest-release).

```bash
python3 skills/au-city-inflation/scripts/cli.py --city Hobart
python3 skills/au-city-inflation/scripts/cli.py --city Sydney --json
python3 skills/au-city-inflation/scripts/cli.py --json
```

Choose Sydney, Melbourne, Brisbane, Adelaide, Perth, Hobart, Darwin or
Canberra (case insensitive). Omit `--city` for all eight plus the ABS
weighted average. One page contains both tables. Totals include the average.

- Quote the city, reference month and ABS source. The all-groups index
  uses September 2025 = 100.0. Compare price **changes**. Index numbers
  cannot establish which city costs more.
- Monthly and annual changes are percentages from the previous month
  and corresponding month a year earlier. Each spending group has only an
  annual change here. Values are strings preserving published precision.
  Housing covers a broad group. Do not equate it with rent alone.
- Release dates are calendar dates. When `release_due` is true in
  Australia/Sydney the next release is due or overdue. Flag that newer
  data could exist. Retrieval time is UTC.
  See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output combines and transposes tables.
