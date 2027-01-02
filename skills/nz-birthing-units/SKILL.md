---
name: nz-birthing-units
description: "List New Zealand birthing units and hospitals by region with Find Your Midwife profile links and local area labels. No midwife availability, operating status or clinical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "New Zealand College of Midwives"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.findyourmidwife.co.nz/birthing-units/search"
  thecolab.allowed_domains: "www.findyourmidwife.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Find Your Midwife regional facility directory

List the College's regions, then use a published region name to see facility categories, local areas and links to the profiles.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --region Northland
python3 scripts/cli.py --region Auckland --json
```

Region names match in full, ignoring case, punctuation, spaces and macrons. A region can include several local area labels. Preserve the category heading even when the name suggests another category. For example, Kaitaia Hospital appears under Birthing Units.

Each response includes every option or every result shown for one region. No further pages. Cite the source URL, total and UTC retrieval time. The directory has no visible effective date and may be outdated. It cannot confirm current operation, staffing, clinical services, availability or which midwives attend a facility. Do not infer care options from the category.

Exit 2 means invalid input, 4 blocked or limited, 5 network failure, 6 changed or unverifiable data. A verified empty facility listing succeeds and leaves service availability unknown.

© New Zealand College of Midwives and site creators. The [terms](https://www.findyourmidwife.co.nz/terms) state that they own site content. No open licence is stated. Check permission for reuse. The lookup only reads directory pages and does not use Google geolocation. See [source notes](references/source-notes.md).
