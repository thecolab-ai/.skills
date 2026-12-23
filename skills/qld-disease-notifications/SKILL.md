---
name: qld-disease-notifications
description: "Look up weekly and year-to-date Queensland notifiable condition counts in Australia, including influenza, RSV, COVID-19, measles and pertussis. Search statewide, by hospital and health service or by public health unit. Excludes prevalence estimates, outbreak predictions and advice."
license: MIT
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Queensland Health"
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
  thecolab.source_url: "https://www.health.qld.gov.au/clinical-practice/guidelines-procedures/diseases-infection/surveillance/reports/notifiable/weekly"
  thecolab.allowed_domains: "www.health.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland disease notifications

Use Python 3.10+ and network access from the skill folder.

```sh
python3 scripts/cli.py influenza
python3 scripts/cli.py RSV --hhs "Metro North" --json
python3 scripts/cli.py COVID-19 --phu Cairns
```

Look up a condition in Queensland Health's [weekly report](https://www.health.qld.gov.au/clinical-practice/guidelines-procedures/diseases-infection/surveillance/reports/notifiable/weekly).
Omit the condition to see the area's labels. Match the full label, a unique
name before parentheses or a unique uppercase acronym shown in parentheses.
Matching ignores punctuation, case, spacing and superscript footnote numbers.
Unknown or ambiguous labels give an error.

Statewide is the default. Choose either a Hospital and Health Service
(`--hhs`) or Public Health Unit (`--phu`) by full name. These are distinct
reporting areas. Coverage differs by level. Never add their counts together.

- Report the area type, area, full condition label and counts by **week
  commencing**. Year-to-date figures run from 1 January through the end
  of the latest reported week. Dates are Queensland calendar dates
  (AEST, UTC+10 year-round).
- Notifications can be delayed or revised. They cannot establish actual
  prevalence or individual risk. Preserve the footnote markers and link to
  the report and [technical notes](https://www.health.qld.gov.au/clinical-practice/guidelines-procedures/diseases-infection/surveillance/reports/notifiable/technical-notes)
  for changes to notification dates, case definitions and area allocation.
- Add `--json` for the feed URL, UTC retrieval time, source snapshot,
  reporting week end (`latest_data`), area and match totals. A changed
  roster, missing counts or a week ending over 16 days ago fails.
  See [source notes](references/source-notes.md).

## Reuse

© The State of Queensland (Queensland Health). The [copyright statement](https://www.health.qld.gov.au/global/copyright-statement)
specifies [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/)
unless otherwise indicated. Retain the copyright notice and attribution.
Commercial sharing of unchanged licensed material is allowed. Do not
distribute modified copyright material. Link to the official report.
