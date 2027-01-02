---
name: nsw-endeavour-outages
description: "Find NSW, Australia electricity outages listed by Endeavour Energy for a suburb or postcode. Returns unplanned or planned incidents, affected suburbs, status, cause and reported incident-wide customer counts. Includes reported start, end and estimated restoration times with unverified time zone. Excludes single-premise feed and individual addresses."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Endeavour Energy"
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
  thecolab.source_url: "https://data.endeavourenergy.com.au/api/explore/v2.1/catalog/datasets/outagecustomerlive"
  thecolab.allowed_domains: "data.endeavourenergy.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Endeavour Energy power outages

Look up NSW outages on the Endeavour Energy network with Python 3.
The default lists unplanned incidents. Use the planned feed to see
proposed maintenance. Add `--area` followed by an exact suburb name
(case insensitive), a four-digit postcode or both, e.g. `--area "Dural NSW 2158"`.

```bash
python3 skills/nsw-endeavour-outages/scripts/cli.py
python3 skills/nsw-endeavour-outages/scripts/cli.py --type planned --json
```

- Quote the incident ID, all listed suburbs, cause if supplied, reported
  status and **incident-wide** number of affected customers. Filtering
  keeps every area on each matching incident. Never attribute a shared
  incident total to one suburb or add repeated counts. Blank causes are
  unknown. Each area's `source_rows` counts feed records. The CLI checks
  grouped page totals before filtering locally. When `complete` is false,
  report skipped incidents or incomplete area coverage from the warning.
  An area search can miss matches even if the returned incidents have full
  area coverage. If `area_coverage_complete`
  is false on an incident, its listed areas may not cover the whole
  incident. Keep the published customer total separate from the area rows.
  Report any `withheld_fields` on individual incidents as unknown.
- This is a periodically updated list. It excludes the separate single
  premise dataset. Individual supply remains unknown even when an incident
  matches. No match or an empty feed cannot confirm normal service.
- Quote the feed's update time (`meta.latest_data`) and UTC retrieval
  time. The update clock lacks an offset. The freshness check assumes UTC
  from observed refreshes. Quote start, end and estimated restoration
  exactly as published with **time zone unknown**. Never convert them to
  local time or infer restoration. Estimates can be past or change. For the operator's
  own display see the [outage map](https://www.endeavourenergy.com.au/power-outages/outage-map).

Contains information from Endeavour Energy's [Unplanned Outages Customer Live](https://data.endeavourenergy.com.au/explore/dataset/outagecustomerlive/)
and [Planned Outages Customer Live](https://data.endeavourenergy.com.au/explore/dataset/plannedoutagecustomer/),
available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
Credit Endeavour Energy and retain licence notices. Share adapted databases
under ODbL and keep them open. This also applies to the grouped fixture
extracts. robots.txt disallows automated access to this path; check that
your use is allowed. [Source details](references/source-notes.md).
