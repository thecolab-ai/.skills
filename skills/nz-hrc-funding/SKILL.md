---
name: nz-hrc-funding
description: "Find New Zealand Health Research Council funding rounds and check HRC Gateway deadlines for application creation, expressions of interest, full applications, rebuttals and results. Calendar dates only, no eligibility or submission."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health Research Council of New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://gateway.hrc.govt.nz/funding/funding-calendar"
  thecolab.allowed_domains: "gateway.hrc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# HRC Gateway funding deadlines

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py find maori --json
python3 scripts/cli.py dates 2027-he-ara-whakahihiko-hauora-fund
python3 scripts/cli.py dates 2027-pacific-health-projects --json
```

Use `find` with an optional part of a round title (ignores case, macrons and quotes, with dashes treated as spaces).
It returns titles, links, slugs and calendar stages from the [calendar](https://gateway.hrc.govt.nz/funding/funding-calendar).
Use `dates` with the exact slug to cross-check the round page and include
**application creation**. This window is absent from `find` and may close
before the first deadline shown there.

If `partial` is true, report `skipped_count` and the affected rounds from
`skipped` (calendar position, title and slug where available). `listed`
includes these rounds. A miss in a partial calendar exits 6.

An empty, missing or damaged calendar exits 6. A miss or unknown slug in a populated calendar is an error. JSON includes matched and listed
round counts, source URLs and UTC retrieval time. No publication date
is shown (`latest_data` is null).

Quote creation and submission windows separately. Calendar results times
go with the corresponding application stage. Rebuttals do not have a separate
results field. Times assume mainland
New Zealand (Pacific/Auckland with daylight saving). Past rounds remain
listed. Do not infer open status from the round year. This lookup cannot
check institutional deadlines, eligibility or an application. It submits nothing.

[Gateway copyright](https://gateway.hrc.govt.nz/privacy) permits printing
HRC copyright information for personal or in-house use. HRC requires prior
written permission to copy, reproduce or adapt that material for other
purposes. Limit use accordingly. Credit the Health Research Council of
New Zealand. MIT covers code. See [source notes](references/source-notes.md).
