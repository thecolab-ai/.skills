---
name: nz-life-expectancy
description: "Look up national New Zealand period life expectancy at birth or a published age by sex and ethnic population, including Stats NZ 95% credible intervals for 2022–2024. Historical population statistics only. Excludes personal forecasts, cohort estimates and regional tables."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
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
  thecolab.source_url: "https://www.stats.govt.nz/assets/Uploads/National-and-subnational-period-life-tables/National-and-subnational-period-life-tables-2022-2024/Download-data/new-zealand-period-life-tables-2022-2024.csv"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ period life expectancy, 2022–2024

Read the national CSV from [Stats NZ's 2022–2024 life tables](https://www.stats.govt.nz/information-releases/national-and-subnational-period-life-tables-2022-2024/). Results are JSON.

```bash
python3 skills/nz-life-expectancy/scripts/cli.py --json
python3 skills/nz-life-expectancy/scripts/cli.py --age 65 --population "NZ total" --json
python3 skills/nz-life-expectancy/scripts/cli.py --age 100+ --sex female --population Māori --json
```

- Default to birth (age 0), both sexes and all available national populations. Use male or female for `--sex`. Population names ignore case. NZ total uses ages 0–104 and 105+. Māori, non-Māori, Pacific, Asian and European or Other use 0–99 and 100+. Keep the CSV age label including any plus sign. No interpolation or summing across populations.
- Report the expected **years remaining** under 2022–2024 death rates, the age label, population and sex. Include the 95% credible interval for the estimate. The interval describes uncertainty in that estimate. These historical figures cannot predict a person's lifespan. No cohort projections or personal advice.
- Give the source link, NZ period (`latest_data`), UTC retrieval time and any partial warning, skipped groups or damaged lines. This lookup covers one specified period only. Wait at least 10 seconds between requests per [robots.txt](https://www.stats.govt.nz/robots.txt).
- © Crown, Stats NZ. Filtered and reformatted under [CC BY 4.0 unless otherwise stated](https://www.stats.govt.nz/about-us/copyright/). See [terms](https://www.stats.govt.nz/about-us/terms-and-conditions/) and [source notes](references/source-notes.md).

A header-only file or a selection with no verifiable estimates exits 6.
