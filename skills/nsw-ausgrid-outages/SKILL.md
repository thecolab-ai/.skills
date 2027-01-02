---
name: nsw-ausgrid-outages
description: "List planned and unplanned power outages reported by Ausgrid in NSW, Australia by suburb, with published customer bands, causes, start times and restoration estimates or actual times. Includes cancelled and restored events. No address or individual supply check."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Ausgrid"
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
  thecolab.source_url: "https://www.ausgrid.com.au/api/outages-map/outages/list?futureDayLimit=90"
  thecolab.allowed_domains: "www.ausgrid.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ausgrid electricity outages

Use Python 3 and the system Australia/Sydney time zone database. This
reads the [Ausgrid list view](https://www.ausgrid.com.au/outages-list)
data in one request. It defaults to unplanned entries. Add
`--type planned` for planned work and `--suburb` with an exact name to
narrow either list. Quote names containing spaces.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Quote the reported status, all listed suburbs, event update and customer
  count. Include the published cause and reason when present. Preserve “less than 10” as a band. The count covers all suburbs
  on the event. Individual supply remains unknown.
- The lists include future work, cancellations and restored events.
  Keep actual restoration separate from an estimated finish. A past
  estimate is marked elapsed and omitted. A missing time is unknown.
- Event times are Sydney local time, including daylight saving.
  Report UTC retrieval and newest event update (`meta.latest_data`).
  The source publishes no separate snapshot time. Counts describe one
  response. Flag partial lists and identify skipped events by row and
  suburb. An incomplete list cannot establish absence. See [source details](references/source-notes.md).

[Ausgrid's disclaimer](https://www.ausgrid.com.au/disclaimer) says
Ausgrid owns or licenses the copyright, allows personal printing and
requires express written permission for reproduction on another website.
Retain attribution and link to the list. Fixtures use synthetic values.
