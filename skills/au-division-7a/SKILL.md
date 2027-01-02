---
name: au-division-7a
description: "Look up Australian Division 7A private company loan benchmark interest rates and Reserve Bank publication dates by 30 June year-end. Excludes substituted accounting periods and loan calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/division-7a-benchmark-interest-rate"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Division 7A benchmark interest rates

Use Python 3.10+ and Sydney time zone data from the repository root.
Run without a year for every row. Supply the four-digit **ending**
year or one consecutive income year such as `2026–27` or `2026/2027`.
Both forms select the row ending 30 June 2027. All commands support `--json`.

```bash
python3 skills/au-division-7a/scripts/cli.py
python3 skills/au-division-7a/scripts/cli.py 2026 --json
python3 skills/au-division-7a/scripts/cli.py 2026–27 --json
```

- Quote the benchmark percentage with the full 30 June year-end.
  For example, 2026 selects the year ending 30 June 2026.
  Cite the [Australian Taxation Office table](https://www.ato.gov.au/tax-rates-and-codes/division-7a---benchmark-interest-rate),
  page update date (`latest_data`), UTC retrieval time, and the separate
  Reserve Bank publication date in the ATO reference. All other dates
  are source calendar dates.
- For private companies with a 30 June year-end only. Substituted accounting
  periods are outside the table. Do not select rates for other periods,
  calculate interest, determine loan status or give tax advice.
- Report `returned` out of `total` published years. Label partial responses
  and list `skipped_years`. A skipped year is unknown. Invalid or unlisted
  years exit 2, missing time zone 3, blocks or rate limits 4, network
  failures 5 and unverifiable data 6.

© Australian Taxation Office for the Commonwealth of Australia.
The ATO copyright notice on the linked page allows copying, adaptation,
modification, transmission and distribution without suggesting endorsement
by the ATO or Commonwealth. See [source notes](references/source-notes.md).

ATO robots.txt excludes utility paths and specific downloads but allows the public tax tables used here.
