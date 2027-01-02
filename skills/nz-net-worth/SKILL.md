---
name: nz-net-worth
description: "Look up New Zealand median and mean individual net worth by age band from Stats NZ's household surveys for June years 2015, 2018, 2021 and 2024. Includes published percentage changes, sampling errors and confidence bounds. Excludes whole-household wealth, current valuations and personal financial advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/assets/Uploads/Household-net-worth-statistics/Household-net-worth-statistics-Year-ended-June-2024/Download-data/household-net-worth-statistics-year-ended-june-2024.csv"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Individual net worth by age in New Zealand

Read the national survey CSV from [Stats NZ's June 2024 net worth release](https://www.stats.govt.nz/information-releases/household-net-worth-statistics-year-ended-june-2024/). Each command returns JSON.

```bash
python3 skills/nz-net-worth/scripts/cli.py --json
python3 skills/nz-net-worth/scripts/cli.py --year 2021 --age-group 65-74 --json
python3 skills/nz-net-worth/scripts/cli.py --year 2015 --age-group 15-24 --json
```

- Select the year ended 30 June in NZ with `--year` (2015, 2018, 2021 revised, or 2024 by default). This is a fixed historical release. The survey covers people aged 15 and over.
- By default get all age groups plus the national total. Choose one with `--age-group` (15-24, 25-34, 35-44, 45-54, 55-64, 65-74, 75+, Total). Ranges also accept an en dash or wording such as `"55 to 64"`. Total is the published estimate across ages. Never add age groups together.
- Give the year, age group, mean or median, estimate and confidence bounds **in thousands of NZ dollars**, and relative sampling error in percent. Retain the uncertainty even when the lower bound rounds to zero. A survey estimate cannot establish a person's wealth.
- From 2018, `change_from_previous` gives Stats NZ's percentage change from `meta.previous_survey_year`. Report the change and its confidence bounds in percent and `sampling_error_pp` in percentage points. Keep these separate from the NZD figures. A null change is unverified. Report `skipped_changes` separately from missing estimates.
- Cite the source URL and UTC retrieval time. Report partial results with skipped estimates, malformed lines and any possible truncation. No pagination. Allow 10 seconds between requests per [robots.txt](https://www.stats.govt.nz/robots.txt).
- © Crown, Stats NZ. Filtered and reformatted under [CC BY 4.0 unless otherwise stated](https://www.stats.govt.nz/about-us/copyright/). See [terms](https://www.stats.govt.nz/about-us/terms-and-conditions/) and [source notes](references/source-notes.md).

A header-only CSV is an incomplete download and exits 6.
