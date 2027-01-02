---
name: act-surgery-activity
description: "Look up Australian Capital Territory public hospital elective surgery waiting list additions and removals by month and financial year to date, including removals for surgery by urgency. Excludes waiting times, queue size and individual cases."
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
  thecolab.source_url: "https://www.data.act.gov.au/d/re73-d7cs"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT elective surgery waiting list activity

Read historical counts from the [ACT Government activity table](https://www.data.act.gov.au/d/re73-d7cs).

```bash
python3 skills/act-surgery-activity/scripts/cli.py --location act
python3 skills/act-surgery-activity/scripts/cli.py --month 2026-08 --location north --json
python3 skills/act-surgery-activity/scripts/cli.py --month 2023-07 --json
```

- Omit `--month` for the latest published month. Use `--location act` for territory totals, `canberra` for Canberra Hospital or `north` for North Canberra Hospital. Omit for all three.
- Give the reporting month (Canberra local time, Australia/Sydney), source URL and UTC retrieval time. Distinguish the latest data month from the portal update. Flag `stale` when the latest month is more than three calendar months behind.
- Report monthly and July-based financial year to date counts separately. Keep removals for surgery separate from removals for other reasons. Only removals for surgery have urgency breakdowns. Adding ACT to hospital counts or All to urgency categories double counts activity.
- These figures cannot establish current queue size, waiting times or individual care. See [source notes](references/source-notes.md) for definitions and errors.

Credit Australian Capital Territory for the filtered and reformatted data. The [ACT copyright statement](https://www.act.gov.au/copyright) generally licenses its website content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with exceptions including third-party material. The dataset lists no separate licence.

The ACT data portal’s robots.txt asks for one second between requests.
