---
name: vic-fishing-limits
description: "Look up Victoria, Australia recreational marine, estuarine or freshwater scale fish by name for VFA size, bag, possession and season wording and exceptions. Excludes shellfish, sharks, area checks and advice."
license: MIT
compatibility: "Requires Python 3.10+ with Melbourne timezone data and network access for live data"
metadata:
  thecolab.category: "outdoors"
  thecolab.source_owner: "Victorian Fisheries Authority"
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
  thecolab.source_url: "https://vfa.vic.gov.au/recreational-fishing/recreational-fishing-guide/catch-limits-and-closed-seasons"
  thecolab.allowed_domains: "vfa.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria scale fish profiles

Run from the skill folder. Select `marine` (includes estuarine species) or
`freshwater`. Use a directory name or unique substring, ignoring case.

```bash
python3 scripts/cli.py marine Snapper
python3 scripts/cli.py freshwater "Murray cod" --json
```

- An exact label takes priority. For multiple partial matches, ask which
  listed label to use. Never pick a species based on similarity.
- Preserve the directory name, profile title, introduction, every field,
  additional text and links. Keep size units, dates, locations and
  exceptions together. Lake lists may follow the table. Include profile
  and directory dates in Melbourne local time and retrieval time in UTC.
- Covers the two scale fish directories in the [Victorian Fisheries Authority guide](https://vfa.vic.gov.au/recreational-fishing/recreational-fishing-guide/catch-limits-and-closed-seasons).
  Report any age warnings for profiles or directories older than 730 days.
  Page updates do not establish rule currency. Images, separate water rules,
  current closures and other species groups are outside coverage. Missing
  fields or profiles leave restrictions unknown. Never infer permission.
- Some cloud requests receive HTTP 403. Use a home connection if blocked.

© State of Victoria. [VFA copyright](https://vfa.vic.gov.au/copyright)
restricts commercial use and provides for personal, in-house or
non-commercial reproduction subject to the Copyright Act.
See [source notes](references/source-notes.md).
