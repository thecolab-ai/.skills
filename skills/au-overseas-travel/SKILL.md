---
name: au-overseas-travel
description: "Australian short-term overseas travel statistics. Look up ABS top ten visitor countries of residence by Australian state of stay or top ten destinations of returning Australian residents nationally, including same-month comparisons. Counts trips only. No visa, migration or flight data."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/industry/tourism-and-transport/overseas-arrivals-and-departures-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABS short-term overseas travel

Read the latest [Overseas Arrivals and Departures, Australia](https://www.abs.gov.au/statistics/industry/tourism-and-transport/overseas-arrivals-and-departures-australia/latest-release)
from the library root with Python 3.10+ and Sydney time zone data.

```bash
python3 skills/au-overseas-travel/scripts/cli.py visitors --country "New Zealand"
python3 skills/au-overseas-travel/scripts/cli.py visitors --state NT --country China --json
python3 skills/au-overseas-travel/scripts/cli.py returns --json
```

- `visitors` groups visitor arrivals by country of residence. Choose state
  or territory of intended stay (NSW, VIC, QLD, SA, WA, TAS, NT, ACT)
  or omit for Australia (AU). `returns` groups Australian resident returns
  by overseas country of stay and has national coverage only.
- The latest reference month selects the top ten. Previous columns only
  compare the same countries for the same calendar month in other years.
  Country labels match exactly ignoring case, for example UK or USA.
  Omit `--country` for the whole top ten. An unlisted country has unknown
  counts. Keep the China exclusion footnote whenever present.
- Values count trips under one year. A traveller can make several trips.
  Most ABS values are rounded to the nearest ten. Do not infer migration
  or sum the top ten to give an overall total.
- Include reference month (`latest_data`), release date, source and UTC
  retrieval time. Flag possible staleness when `release_due` is true on
  the Sydney calendar. One page, `returned` of ten for the chosen table.
  See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output normalises dates and counts.
