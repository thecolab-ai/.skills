---
name: nt-crime-statistics
description: "Look up monthly recorded offences in Australia’s Northern Territory by NT Police reporting region and category. Includes published type, assault alcohol and domestic violence breakdowns. No personal records, safety ratings or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "justice"
  thecolab.source_owner: "Northern Territory Government, Attorney-General’s"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "12h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.nt.gov.au/"
  thecolab.allowed_domains: "data.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT Police recorded offence statistics

Use `scripts/cli.py` for one calendar month in the [NT open data portal](https://data.nt.gov.au/dataset/?q=NT+crime+statistics) release labelled Current. These are counts of recorded offences. They cannot establish personal risk, unique incidents, victims or offending rates.

```bash
python3 scripts/cli.py --region Darwin --category 02
python3 scripts/cli.py --month 2026-10 --region "Alice Springs" --json
python3 scripts/cli.py --region "NT Balance" --category 11 --json
```

- Omit the month for the latest **published** month. The CSV begins December 2023. Give `meta.month`, `latest_data` (last month in release), `as_at` (extraction date) and UTC retrieval time. NT dates use ACST (UTC+09:30 all year).
- The latest three months are provisional. Counts can change in later releases, including older months. A November 2023 system change broke the series, and April 2025 reclassification can shift category totals between releases. Do not mix vintages. Monthly counts can vary seasonally.
- `--region` matches a reporting region exactly, ignoring case. Omit for all seven. NT Balance combines the remaining areas, including unknown localities. It is not a Territory total.
- `--category` accepts 01 homicide, 02 assault, 03 sexual offences, 04 harm or endanger persons, 05 robbery, blackmail and extortion, 061 dwelling burglary, 062 non-residential burglary, 07 theft and 11 property damage. Omit for all published categories.
- Each result is one region and category. `breakdown` splits the total into types and, for assault, joint alcohol and domestic violence involvement. The two flags can overlap. A dash is the published placeholder. Count each row once. Unreported combinations are unknown. No matching rows is an error.

Include `meta.attribution` with the [Creative Commons Attribution terms](https://data.nt.gov.au/about) and state that counts were filtered and grouped. The portal's robots.txt disallows automated access to this path; check that your use is allowed. See [source notes](references/source-notes.md).
