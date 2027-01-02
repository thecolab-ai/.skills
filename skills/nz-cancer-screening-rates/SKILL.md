---
name: nz-cancer-screening-rates
description: "What percentage of eligible New Zealanders are up to date with breast, bowel and cervical cancer screening, by year and by ethnic group (Māori, Pacific, Asian, European/Other), from the Ministry of Health's annual Health and Independence Report. Use for mammogram, smear or HPV test and bowel test kit coverage or participation rates, whether screening is rising or falling, and gaps between groups. National figures only, no districts, clinics or GP practices. Does not cover cancer cases, deaths or survival, personal eligibility, or how to book a test."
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

# NZ cancer screening rates

Reads the newest [Health and Independence Report](https://www.health.govt.nz/about-us/corporate-publications/health-and-independence-reports)
and the CSV behind each screening chart.

```bash
python3 skills/nz-cancer-screening-rates/scripts/cli.py latest --json
python3 skills/nz-cancer-screening-rates/scripts/cli.py latest --programme bowel --group Total --json
python3 skills/nz-cancer-screening-rates/scripts/cli.py history --programme cervical --group Māori --json
python3 skills/nz-cancer-screening-rates/scripts/cli.py history --year 2020 --group Total --json
```

- `--programme` is `breast`, `bowel` or `cervical`. `--group` is `Total`, `Māori`, `Pacific peoples`,
  `Asian peoples` or `European/Other`. Leave either out for all of them.
- Always give the date with the figure. `as_at` is the month the report states for its newest figure, and the
  programmes differ (bowel can be months behind). `published` is when the report came out.
- `percent` is a percentage of eligible people. The source prints fractions (0.683 is 68.3%).
- Each programme is measured its own way. `meta.programmes[].report_says` holds the report's own wording on
  definition, age range and target. Bowel is *participation* (invited people who returned a usable kit). Breast
  is a two-year coverage rate. Cervical is people up to date with testing. Do not rank one against another.
- Older years are revised in each report. Do not mix figures from two reports into one trend.
- If `partial` is true, name what is in `skipped_records`.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 report or file changed.

Ministry content is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified
([copyright page](https://www.health.govt.nz/about-this-site/copyright)). Credit the Ministry of Health and the
data owner in `data_from`, which is Health New Zealand. See [source notes](references/source-notes.md).
