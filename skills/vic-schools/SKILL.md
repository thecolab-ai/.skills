---
name: vic-schools
description: "Find schools in Victoria, Australia by suburb, name, postcode, sector, school type, local council or map box. Returns phone numbers and locations from the annual state directory, including non-government schools. Excludes school zones and enrolment decisions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://discover.data.vic.gov.au/dataset/school-locations-2026"
  thecolab.allowed_domains: "discover.data.vic.gov.au,content.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian schools

Use the latest annual School Locations register on DataVic. Run from here.

```bash
python3 scripts/cli.py --name "Ballarat High School"
python3 scripts/cli.py --postcode 3550 --sector government --type secondary --json
python3 scripts/cli.py --bbox 144.336,-38.158,144.345,-38.15 --format geojson
```

- Combine one or more local filters. Match part of the school name (`--name`)
  or local government area (`--council`), exact physical address town
  (`--suburb`) or four-digit physical postcode. Text ignores case.
- Sector is Government, Catholic or Independent. Type is Primary, Secondary,
  Pri/Sec, Special or Language. Primary and Secondary searches each exclude
  combined Pri/Sec schools. Use the published spelling for towns.
- `--bbox` includes points on the edges, in WGS84 west,south,east,north
  order. GeoJSON point coordinates are longitude then latitude (X,Y).
- The whole register is checked before filtering. The first 25 matches in
  file order are returned. Use `--limit` from 1 to 200. Report `matched`,
  `returned` and `truncated` together. No matches exit 2.
- Cite the edition and release date (`latest_data`). Dates use
  Australia/Melbourne. Retrieval is UTC. `historical` flags earlier years.
  Names and school numbers may repeat. Region and area refer to the
  administration campus. Some listings carry codes other than O. Preserve
  School_Status as published. Current operation, catchment boundaries and
  enrolment availability are unknown. Missing phone numbers are unknown.

## Access and attribution

Credit the Victorian Department of Education, [School Locations](https://discover.data.vic.gov.au/dataset/school-locations-2026)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and indicate
changes. This skill selects fields and records, trims whitespace and formats
coordinates. On both [DataVic](https://discover.data.vic.gov.au/robots.txt)
and the [download host](https://content.vic.gov.au/robots.txt), robots.txt
disallows automated access to this path. Check that your use is allowed.
Allow at least ten seconds between DataVic calls.

See [source notes](references/source-notes.md) for directory selection and tests.
