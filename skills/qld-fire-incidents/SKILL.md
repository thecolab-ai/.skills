---
name: qld-fire-incidents
description: "Look up Queensland Fire Department bushfire incidents, smoke notifications and warning listings by place or map box. Includes CAP message expiry and approximate locations. Excludes real-time fire boundaries, confirmation of active threats and safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Queensland Fire Department"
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
  thecolab.source_url: "https://publiccontent-gis-psba-qld-gov-au.s3.amazonaws.com/content/Feeds/BushfireCurrentIncidents/bushfireAlert_capau.xml"
  thecolab.allowed_domains: "publiccontent-gis-psba-qld-gov-au.s3.amazonaws.com,www.fire.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland fire incident listings

Read one Queensland Fire Department (QFD) bushfire report. Run from this directory

```bash
python3 scripts/cli.py
python3 scripts/cli.py --place Baree --json
python3 scripts/cli.py --bbox 146,-21,149,-18 --format geojson
```

- Start without filters to see available locations. `--place` searches the
  published location field by substring, ignoring case. Labels change and
  an absent place returns an error. This is a text search only.
- `--bbox west,south,east,north` tests inclusive containment of the CAP circle
  centre after any place filter. GeoJSON uses WGS84 longitude, latitude in
  decimal degrees. `circle_radius_km` is the published radius in kilometres.
  Points show only the general area. They cannot establish fire extent,
  direction of travel or whether an address is in a warning area.
- Preserve the headline, alert level, link, message time and expiry alongside
  the report time, retrieval time, attribution and partial coverage notice.
  Queensland uses AEST (UTC+10) year round. `expired` compares the message
  expiry with retrieval time. Even a fresh report can list expired messages.
  Neither expiry nor the absence of a match establishes current fire status
  or safety. Listings may include permitted burns and smoke notifications.
- The [QFD page](https://www.fire.qld.gov.au/Current-Incidents) carries
  current warnings and incidents. Updates can lag. The CLI omits instructions,
  warning polygons and full warning text. `feed_total` and `paging_complete`
  refer to the single report before local filtering.

## Source and reuse

[Queensland current bushfire incidents](https://www.data.qld.gov.au/dataset/queensland-fire-and-rescue-current-bushfire-incidents)
lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit Queensland Fire Department. The CLI selects CAP fields, converts
circles to points and flags expired messages. See `references/source-notes.md`
for freshness checks. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for a live check.
