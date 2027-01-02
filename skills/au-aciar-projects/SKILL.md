---
name: au-aciar-projects
description: "Check Australia’s ACIAR agricultural research project budget, commissioned organisation, locations, program and duration by project code. Published budgets only, no payment or application data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Centre for International Agricultural Research"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.aciar.gov.au/project"
  thecolab.allowed_domains: "www.aciar.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian agricultural research projects

Read one [ACIAR project](https://www.aciar.gov.au/project) by published code.
Use the letters, four-digit year and three-digit number, separated by slashes
or hyphens. Preserve leading zeros. Case is ignored.

```sh
python3 scripts/cli.py CROP/2025/106
python3 scripts/cli.py hort-2022-125 --json
```

- Report the project code, title, program, locations, commissioned organisation,
  budget in AUD and listed start and end months together. The budget gives no
  verified payment or disbursement figure. No application or current status lookup.
- Cite the project URL, page update date (`latest_data`, Canberra local date)
  and UTC retrieval time. Include warnings for old pages, past end months or
  an unknown commissioned organisation. Partners may differ from that organisation.
- Only standard code-based project paths are checked. Some older or renamed pages
  use other paths. A missing page cannot rule out a project.
- Some requests from cloud servers return HTTP 403. Try a home connection.
  Exit 2 means invalid input or missing page, 3 missing time zone, 4 blocked or
  rate limited, 5 fetch failure and 6 unverifiable project data.

## Source and reuse

© Australian Centre for International Agricultural Research. The [disclaimer](https://www.aciar.gov.au/disclaimer)
notes frequent updates and third-party material. No open licence verified. Check
permission for redistribution or commercial use. [robots.txt](https://www.aciar.gov.au/robots.txt)
disallows automated access to the project search path. This skill reads only
individual project detail paths. See [source notes](references/source-notes.md).
