---
name: au-wage-growth
description: "Australian Wage Price Index growth by industry, state or sector. Look up latest ABS quarterly and yearly changes in hourly rates excluding bonuses, including adjusted national figures. No salary levels or award entitlements."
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/wage-price-index-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian wage growth

Read the latest [ABS Wage Price Index](https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/wage-price-index-australia/latest-release)
from the repository root with Python 3.10+ and Australia/Sydney zone data.

```bash
python3 skills/au-wage-growth/scripts/cli.py sector
python3 skills/au-wage-growth/scripts/cli.py industry --match 'Health care' --json
python3 skills/au-wage-growth/scripts/cli.py state --match WA
```

- Report the percentage change in total hourly rates of pay excluding
  bonuses from the previous quarter and the same quarter a year earlier.
  These data describe changes in wage rates. They cannot establish a
  worker's pay, award entitlements or inflation-adjusted purchasing power.
- Use `sector` for Australia, private or public sector. Keep trend,
  seasonally adjusted and original estimates separate. The national
  `industry` and all-industry `state` tables use original data only.
  No industry by state breakdown.
- Match a case-insensitive industry or sector substring or an exact state
  code (NSW, VIC, QLD, SA, WA, TAS, NT, ACT, AU). Omit the filter for the
  complete table. Report matches out of total rows including aggregates.
- Cite source, quarter ending month (`latest_data`), release date, series
  basis and UTC retrieval time. Flag a due or overdue release in Sydney.
  See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output normalises names and numbers.
