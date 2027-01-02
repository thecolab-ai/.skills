---
name: nt-planned-outages
description: "Look up Northern Territory planned outages and maintenance by suburb or region, including Darwin, Palmerston and Alice Springs. Read Power and Water Corporation’s scheduled times, affected streets and work orders in progress or in the next 14 days. Excludes unexpected faults and real-time supply checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Power and Water Corporation"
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
  thecolab.source_url: "https://www.powerwater.com.au/customers/outages"
  thecolab.allowed_domains: "www.powerwater.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT planned outages

Use `scripts/cli.py` to read [Power and Water's notices](https://www.powerwater.com.au/customers/outages).
One request returns the published planned work in progress and scheduled to start in the next 14 days.

```bash
python3 skills/nt-planned-outages/scripts/cli.py works --json
python3 skills/nt-planned-outages/scripts/cli.py works --place Darwin --service power
```

- `--place` matches part of a region or suburb, ignoring case. Darwin includes Darwin Rural. Multi-suburb notices retain the entire street list. A matching suburb alone does not establish that a property is affected.
- `--service` accepts `power`, `water` or `vegetation-management`. Omit it to see all listed planned services. Unknown places and no matches give an error. Supply status remains unknown.
- Times use Darwin ACST (UTC+09:30 year-round). Windows can cover a project lasting months with only a short interruption. Keep the impact text alongside the dates. A scheduled end does not confirm restoration.
- Notices are updated between 6 am and 10 pm. The page has no verified last-update timestamp. Cite the source URL and UTC retrieval time. This skill excludes unplanned faults, resolved work and the separate 24-hour trial page.

A cloud server returned the listing twice and then blocked a smoke request. If blocked, run from a home connection. A New Zealand home connection returned the same notices.

JSON uses `scripts/provenance.py`. The metadata counts eligible notices before and after filtering. All matches are returned. Optional fields such as street details are null when absent. Check the [source notes](references/source-notes.md) for parsing and verification details.

[Power and Water's copyright notice](https://www.powerwater.com.au/disclaimer) limits use to private purposes such as research, personal or non-commercial use. Copying, storing, altering or distributing material requires express written consent. No commercial reuse licence is provided.
