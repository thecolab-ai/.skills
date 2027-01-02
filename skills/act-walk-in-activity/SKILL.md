---
name: act-walk-in-activity
description: "Look up Australian Capital Territory walk-in centre visits, reported median wait figures and outcomes including GP and emergency department referrals by centre, month and financial year to date. Excludes live queues and medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "health"
  thecolab.source_owner: "ACT Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/5yvp-n5nr"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT walk-in centre activity

Look up historical presentations, median wait figures and outcomes from the [ACT activity table](https://www.data.act.gov.au/d/5yvp-n5nr) and [performance table](https://www.data.act.gov.au/d/d5kk-wen7).

```bash
python3 skills/act-walk-in-activity/scripts/cli.py --location ACT
python3 skills/act-walk-in-activity/scripts/cli.py --month 2026-08 --location "Weston Creek" --json
python3 skills/act-walk-in-activity/scripts/cli.py --month 2023-07 --json
```

- Omit the location for all five centres and the ACT total. Accepts ACT, Belconnen, Dickson (also Inner North), Gungahlin, Tuggeranong and Weston Creek, case insensitive. Centre names may end in WiC or Walk-in Centre.
- Omit the month for the latest period with a verified row in either table. Report the month in Canberra local time (Australia/Sydney), both sources, their individual latest months and portal updates, and UTC retrieval time. Flag stale data if either latest month lags by more than three calendar months.
- Report monthly and July-based financial year to date values separately. Presentations are counts, outcomes are percentages and the median wait is labelled only “Number”. Its duration unit is unknown in this feed. Never infer live queues or add the ACT total to individual centres.
- Disclose partial coverage and identify missing measures as unknown. If a table fails, the latest month and totals cover only the available data. See [source notes](references/source-notes.md).

Credit Australian Capital Territory for the filtered and reformatted data. The [ACT copyright statement](https://www.act.gov.au/copyright) generally licenses its website content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with exceptions including third-party material. Neither table lists a separate licence.

The ACT data portal’s robots.txt asks for one second between requests.
