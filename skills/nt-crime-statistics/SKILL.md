---
name: nt-crime-statistics
description: "Look up monthly recorded offences in Australia’s Northern Territory by NT Police reporting region and category. Includes published type, assault alcohol and domestic violence breakdowns. No personal records, safety ratings or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "law-and-safety"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.nt.gov.au/"
  thecolab.allowed_domains: "data.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT Police recorded offence statistics

Use `scripts/cli.py` for one calendar month in the [NT open data portal](https://data.nt.gov.au/dataset/?q=title%3A%22Current%20-%20NT%20Crime%20Statistics%22) release labelled Current. These are counts of recorded offences. They cannot establish personal risk, unique incidents, victims or offending rates.

```bash
python3 scripts/cli.py --region Darwin --category 02
python3 scripts/cli.py --month 2026-10 --region "Alice Springs" --json
python3 scripts/cli.py --region "NT Balance" --category 11 --json
python3 scripts/cli.py --sa2 "East Arnhem" --category 02 --json
```

- Omit the month for the latest **published** month. The CSV begins December 2023. Give `meta.month`, `latest_data` (last month in release), `as_at` (extraction date) and UTC retrieval time. NT dates use ACST (UTC+09:30 all year).
- The latest three months are provisional. Counts can change in later releases, including older months. A November 2023 system change broke the series, and April 2025 reclassification can shift category totals between releases. Do not mix vintages. Monthly counts can vary seasonally.
- `--region` matches a reporting region exactly, ignoring case. Omit for all seven. NT Balance combines the remaining areas, including unknown localities. It is not a Territory total.
- Use `--sa2` for one published Statistical Area 2 within NT Balance. Match the full name, ignoring case, accents, quotes and dash style. Quote `statistical_area_2` with these results. The other reporting regions have no SA2 labels in this release.
- `--category` accepts 01 homicide, 02 assault, 03 sexual offences, 04 harm or endanger persons, 05 robbery, blackmail and extortion, 061 dwelling burglary, 062 non-residential burglary, 07 theft and 11 property damage. Omit for all published categories.
- Each result is one region and category. `breakdown` splits the total into types and, for assault, joint alcohol and domestic violence involvement. The two flags can overlap. A dash is the published placeholder. Count each row once. Unreported combinations are unknown. A filter miss in a populated series is an error. A header-only release is incomplete and exits 6. Report `meta.skipped_count` and the CSV rows in `meta.skipped`. If `meta.partial` is true the selected total is unknown. Never sum the remaining groups as a complete total.

Include `meta.attribution` with the [Creative Commons Attribution terms](https://data.nt.gov.au/about) and state that counts were filtered and grouped. See [source notes](references/source-notes.md).

[robots.txt](https://data.nt.gov.au/robots.txt) disallows /api/ and sets `Crawl-Delay: 10`. The CLI reads the public HTML listing, release page and CSV, waiting 10 seconds between requests. Wait at least 10 seconds between runs.
