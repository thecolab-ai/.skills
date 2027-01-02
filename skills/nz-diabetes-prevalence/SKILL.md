---
name: nz-diabetes-prevalence
description: "How common diabetes is in New Zealand: the estimated rate per 1,000 people in each of 20 health districts and nationally (newest year), and how the national rate has changed since 2014 for each age group and ethnic group. Use for diabetes rate in my district, is diabetes rising, or diabetes by age or ethnicity. From the Virtual Diabetes Register as published in the Health and Independence Report. Type 1 and type 2 are not separated. Does not give suburb, clinic or district trend figures, diabetes complications or treatment, or health advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Ministry of Health"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.health.govt.nz/about-us/corporate-publications/health-and-independence-reports"
  thecolab.allowed_domains: "www.health.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ diabetes prevalence

Reads the diabetes figures in the newest
[Health and Independence Report](https://www.health.govt.nz/about-us/corporate-publications/health-and-independence-reports),
through the CSV files the Ministry of Health publishes beside them.

```bash
python3 skills/nz-diabetes-prevalence/scripts/cli.py district --json
python3 skills/nz-diabetes-prevalence/scripts/cli.py district --district "Counties Manukau" --json
python3 skills/nz-diabetes-prevalence/scripts/cli.py age --group 25-34 --json
python3 skills/nz-diabetes-prevalence/scripts/cli.py ethnicity --year 2024 --json
```

- Rates are estimated people with diabetes per 1,000 people. Always give the data year (`year`), which is well before
  the `published` date.
- `district` has one year only, for the 20 former district health board areas and `National`. There is no district trend.
- `age` and `ethnicity` are national and run from 2014. Without `--year` they return every year.
- District and ethnicity rates are age-standardised. Age-group rates are not. Do not compare the two kinds.
- The source shows `Indian` separately. Other Asian peoples are inside `European/Other`, so there is no Asian figure.
- These are estimates from health system records, type 1 and type 2 together. `report_says` carries the report's own
  sentence with the estimated number of people.
- If `partial` is true, name what is in `skipped_records`. If `stale` or `edition_warning` is present, say so.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 report changed.

Ministry content is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified
([copyright page](https://www.health.govt.nz/about-this-site/copyright)). Credit the Ministry of Health and
Health New Zealand's Virtual Diabetes Register. See [source notes](references/source-notes.md).
