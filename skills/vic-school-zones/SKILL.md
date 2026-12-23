---
name: vic-school-zones
description: "Find Victorian government school zones in Australia for a family’s location, school year and grade, including overlapping standalone zones. No address geocoding, enrolment decisions or property research."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Victorian Department of Education"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://discover.data.vic.gov.au/dataset/victorian-government-school-zones-2027"
  thecolab.allowed_domains: "discover.data.vic.gov.au,content.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian government school zones

Use for families seeking government school enrolment only. The department
says these boundaries should not be relied on for property purchases or by
other parties. Report mapped polygons only. They do not establish eligibility,
availability or admission. Some schools, including specialist and selective
entry schools, have no zone here.

Run from the skill directory. Specify a school year (2026 or 2027 until
each ends in Melbourne), then `prep` or grade `1` through `12`.

```bash
python3 scripts/cli.py 2027 7 --point 145.231 -37.991 --json
python3 scripts/cli.py 2027 prep --bbox 144.7739,-37.7371,144.7741,-37.7369 --format geojson
```

Use WGS84 decimal degrees, longitude first. A point matches interiors and
edges. A box (west,south,east,north) matches any intersection, including
touches. Both filters run locally on the full annual archive, about 11 MB.
GeoJSON returns whole polygons. Allow ten seconds between catalogue calls.

Keep all matches with school, campus, layer, grade range and relation.
Separate polygons can share an entity code. Standalone zones may overlap
integrated zones. A location near an edge, an imprecise pin or no match needs
verification with the department. No address lookup is included.

`meta.total` counts applicable polygons before filtering, `returned` counts
matches and `latest_data` is the boundary year. Cite the catalogue update
date, archive URL and UTC retrieval time. Credit Victorian Department of
Education, [DataVic 2026](https://discover.data.vic.gov.au/dataset/victorian-government-school-zones-2026)
or [2027](https://discover.data.vic.gov.au/dataset/victorian-government-school-zones-2027),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The skill filters
the source and adds layer and relation. See [source notes](references/source-notes.md).
