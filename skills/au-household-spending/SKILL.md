---
name: au-household-spending
description: "Australian household spending changes by state or territory in the latest ABS Monthly Household Spending Indicator. Compare monthly movements for food, transport, hotels and restaurants, recreation and other categories at current prices. No household budgets, retail turnover or inflation-adjusted volumes."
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/finance/monthly-household-spending-indicator/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Monthly household spending by state and category

Use Python 3.10+ from the library root to read the [ABS Monthly Household Spending Indicator](https://www.abs.gov.au/statistics/economy/finance/monthly-household-spending-indicator/latest-release).

```bash
python3 skills/au-household-spending/scripts/cli.py --state NT
python3 skills/au-household-spending/scripts/cli.py --state TAS --json
python3 skills/au-household-spending/scripts/cli.py --json
```

- Select NSW, VIC, QLD, SA, WA, TAS, NT, ACT or AU for Australia. Omit
  `--state` to see all nine areas. One release page, no paging.
- Report the area, both months, basis and ABS source. Each
  `monthly_change_pct` is the seasonally adjusted percentage change in
  spending at current prices from the preceding month. Price movements
  can affect these estimates. The indicator covers selected categories
  of household spending. It cannot tell you what one household spent.
- Use the published Total. Do not add category changes. Strings preserve
  precision, including a published 0.0. Estimates can be revised.
- Include the publication and next release dates. Flag possible staleness
  when `release_due` is true in Australia/Sydney. Retrieval time is UTC.
  See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output combines and transposes tables.
