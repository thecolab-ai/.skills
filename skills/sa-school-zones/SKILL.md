---
name: sa-school-zones
description: "Look up South Australian public school zones and preschool catchments at a coordinate for a selected enrolment year and year level. Returns mapped intersections only, without bus routes or enrolment decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Department for Education, Government of South Australia"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.education.sa.gov.au/parents-and-families/enrol-school-or-preschool/find-a-school-zone-or-preschool-catchment-area"
  thecolab.allowed_domains: "www.education.sa.gov.au,lsa.geohub.sa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Australian school zones

Use a WGS84 point in decimal degrees. Coordinates go to the public South Australian
map service. Use a public location or a point the user agrees to share.
Choose the actual enrolment year and one level from `preschool`, `primary`
or a secondary year from `7` through `12`. The current and next calendar
years in Adelaide are accepted where supported by the 2026 and 2027 maps.

```sh
python3 scripts/cli.py --year 2027 --level 7 --lat -34.9285 --lon 138.6007
python3 scripts/cli.py --year 2027 --level primary --lat -34.97 --lon 138.59
python3 scripts/cli.py --year 2027 --level preschool --lat -34.9285 --lon 138.6007 --json
```

Report every visible intersecting polygon, including overlaps. Names and
organisation numbers are from the zone layer and can include abbreviations.
The enrolment year is the source period. The last boundary update is unknown.
The UTC retrieval timestamp records the lookup. Pass on partial warnings and
skipped rows. A verified empty intersection succeeds and leaves the local school unknown.

The [department finder](https://www.education.sa.gov.au/parents-and-families/enrol-school-or-preschool/find-a-school-zone-or-preschool-catchment-area)
also covers nearby schools and bus routes. Confirm addresses and boundaries
there. This lookup cannot establish enrolment, capacity, an operating site or
a right to attend. The service tests polygon intersection, including edges.

## Source and reuse

[Find a School map layers](https://lsa.geohub.sa.gov.au/server/rest/services/Hosted/FindASchool19/FeatureServer) from the
Department for Education, Government of South Australia.
[Government copyright](https://www.education.sa.gov.au/copyright) permits reproduction
with attribution subject to specific terms and third-party rights. Alteration
requires permission. No separate commercial licence is stated for these layers.
See [source notes](references/source-notes.md) for query and error details.

SA Education robots.txt excludes /search and /uploads/, which this lookup avoids.
