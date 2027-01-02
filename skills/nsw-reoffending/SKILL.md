---
name: nsw-reoffending
description: "Look up New South Wales (Australia) 12-month reoffending rates and counts by year and optional gender for adults and young people after non-custodial outcomes or release from sentenced custody. Statewide annual cohorts only."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Bureau of Crime Statistics and Research"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://bocsar.nsw.gov.au/topic-areas/re-offending.html"
  thecolab.allowed_domains: "bocsar.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW reoffending within 12 months

Use the default for the latest complete cohort. Select the NSW calendar
year of the reference contact or release with `--year`. The 2024 cohort
was followed through 2025, with finalisations captured through March 2026.

```bash
python3 skills/nsw-reoffending/scripts/cli.py
python3 skills/nsw-reoffending/scripts/cli.py --year 2000 --json
python3 skills/nsw-reoffending/scripts/cli.py --year 2024 --gender female --json
```

- Omit `--gender` for statewide totals. Use `--gender female` or
  `--gender male` to read that published subgroup in each table. Quote
  the subgroup label and its own denominator, including small cohorts.
- Report the year, group, people reoffending, cohort size and percentage
  together. Four statewide groups cover adults and young people after
  non-custodial outcomes or release from sentenced custody. The youth
  non-custodial group includes conferences and cautions. Preserve the
  caveat about the inconsistent adult table title.
- Each group counts distinct people using the first relevant contact in
  the year. A new qualifying offence must occur within 12 months and be
  finalised within 15 months. Give the source definitions. Do not sum
  cohorts or infer individual risk.
- No paging. A partial response has unknown or inconsistent values as
  null. Report any skipped tables by name and count. Give the workbook link, page date and UTC retrieval time.
- Acknowledge "Source: NSW Bureau of Crime Statistics and Research".
  [Department terms](https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html)
  specify CC BY 4.0 unless otherwise stated, with exceptions including
  logos, third-party and personal material. Identify adaptations.

See [source notes](references/source-notes.md). `scripts/provenance.py`
formats results. `scripts/test_contract.py` checks fixtures offline and
`scripts/smoke_test.py` checks the latest cohort live.

BOCSAR robots.txt excludes search and HTML pages with query strings, which this lookup avoids.
