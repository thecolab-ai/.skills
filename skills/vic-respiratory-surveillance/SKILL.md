---
name: vic-respiratory-surveillance
description: "Check Victoria, Australia's latest fortnightly respiratory surveillance report for COVID-19, influenza (overall, A and B) and RSV. Returns two weeks of notified cases and published activity levels. No admissions, individual risk, forecasts or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "health"
  thecolab.source_owner: "Victorian Department of Health"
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
  thecolab.source_url: "https://www.health.vic.gov.au/infectious-diseases/victorian-respiratory-surveillance-report"
  thecolab.allowed_domains: "www.health.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria respiratory notifications

Read the [Victorian Department of Health fortnightly report](https://www.health.vic.gov.au/infectious-diseases/victorian-respiratory-surveillance-report)
from the skill directory. Allow ten seconds between the listing and the Word file
for the site's crawl delay.

```bash
python3 scripts/cli.py --json
```

Omit `--json` for a table. Quote the report date, both week endings and the
coverage caveat with the counts. Reporting weeks run Sunday through Saturday
in Victoria (Australia/Melbourne, AEST or AEDT). The five rows cover COVID-19,
influenza overall, influenza A, influenza B and RSV. Use the published overall
influenza number. Subtypes overlap with the overall series and share its
activity level.

These are laboratory notifications. Testing and revisions affect counts.
Report the influenza and RSV laboratory coverage in `meta.coverage`.
The percentages can change. Counts cannot establish community prevalence.

`meta.latest_data` is the latest week ending, `data_as_at` the data cut-off,
`published` the report date and `retrieved_at` UTC. Include any `meta.warning` for unknown activity levels, early releases or reports over 21 days old.
Reports more than two days ahead or with future data
cut-offs return an error. See [source notes](references/source-notes.md).

[Copyright](https://www.health.vic.gov.au/copyright) rests with the State of
Victoria or its licensors. Limited copies are allowed under the Copyright Act
1968 (Cth), including for research, study, criticism, review or news reporting.
The site restricts reproduction and other reuse, particularly commercial use.
No report documents or charts are bundled.
