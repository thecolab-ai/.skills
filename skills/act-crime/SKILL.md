---
name: act-crime
description: "Look up ACT Policing monthly reported offences and other activities in Canberra, Australia, by reporting district or territory. Includes assault, burglary, vehicle theft and traffic notices. No suburb detail or crime risk scores."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "ACT Policing"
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
  thecolab.source_url: "https://police.act.gov.au/crime-statistics"
  thecolab.allowed_domains: "police.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT reported offences and other activities

Read one district and month from the [ACT Policing monthly spreadsheet](https://police.act.gov.au/crime-statistics).
Defaults to the Australian Capital Territory and the latest reported month.
Use the reporting area name from `meta.areas`. Matching ignores case, accents,
quotes and dash variants.

```bash
python3 skills/act-crime/scripts/cli.py --json
python3 skills/act-crime/scripts/cli.py --area Belconnen --month 2026-10
python3 skills/act-crime/scripts/cli.py --area "Molonglo District" --month 2014-01 --json
```

- Report the area, month reported (Canberra local calendar), as-at date,
  workbook URL and UTC retrieval time. The reporting month can differ from
  when the event occurred. Counts may be revised.
- Keep the activity labels. The published total includes traffic notices,
  road fatalities and injury collisions. Never present it as total crimes,
  victims or offenders. ACT includes all reporting areas, including Other
  Areas. The quarterly suburb map is separate.
- One record per matching area, with all categories and no pagination.
  Month coverage runs from `first_month` through `latest_data`.
- If `partial`, give `skipped_count` and the area, month and activity in
  `skipped`. This includes districts used for verification. Missing counts
  are unknown. Keep the published total separate from the readable counts.
- Exit 2 means invalid input. The site sometimes refuses downloads with
  HTTP 403 (exit 4). Stop on refusal. Exit 5 indicates an unavailable
  service and 6 an unverifiable sheet. Report any age warning.

Copyright ACT Policing. No open licence or commercial reuse permission
identified for the monthly download. Link to the source for reference.
The [AFP disclaimer](https://police.act.gov.au/disclaimer) gives no guarantee
of completeness or correctness.

See [source notes](references/source-notes.md) for checks.
`scripts/provenance.py` formats results. `scripts/test_contract.py` runs
offline and `scripts/smoke_test.py` checks one live area.

The robots.txt exclusions for system paths and amber alerts leave the statistics page and workbook accessible.
