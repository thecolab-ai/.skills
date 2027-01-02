---
name: brisbane-traffic-cctv
description: "Find Brisbane City Council traffic management CCTV camera IDs, intersections and coordinates by suburb or street in Queensland, Australia. Excludes enforcement lists, footage, live webcams and recording status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/traffic-cctv-cameras/information/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane traffic management CCTV

Use `scripts/cli.py` to look up locations in the council register. A listing
does not establish coverage, operation, footage availability or enforcement.

```bash
python3 skills/brisbane-traffic-cctv/scripts/cli.py search --suburb "Brisbane City" --street Edward --json
python3 skills/brisbane-traffic-cctv/scripts/cli.py search --street "Elizabeth St & Edward St" --json
python3 skills/brisbane-traffic-cctv/scripts/cli.py search --key BCC3090
python3 skills/brisbane-traffic-cctv/scripts/cli.py search --bbox 153.027,-27.470,153.028,-27.469 --format geojson
```

With no filters, `search` lists the register. Filters combine locally.
`--suburb` matches a complete suburb in the register, ignoring case. An
unrecognised suburb is an error in a populated register. An empty register succeeds.
`--key` matches a complete camera ID. `--street` matches a case-insensitive
substring or street names in either order separated by `/`, `&` or `and`.
Repeat `--street` to require all fragments. Common street types such as
Street and Road can be omitted in the register. A name match cannot
confirm the street type. Keep the published label and any annotations.
Zero matches means no matching records in the returned
data. The WGS84 box includes points on its edges, in west, south, east, north
order in decimal degrees. GeoJSON uses longitude then latitude.

Report the council update date, source, UTC retrieval time, matched and total
counts. If `meta.partial` is true, report the overdue update or skipped rows
and avoid conclusions about missing cameras. See [source notes](references/source-notes.md).

[Brisbane City Council](https://data.brisbane.qld.gov.au/explore/dataset/traffic-cctv-cameras/information/)
publishes the data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit © Brisbane City Council, acknowledge suburbs based on Australian Bureau
of Statistics data, link the licence and indicate changes. The
[portal terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply to automated access. [robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to the `/api/` paths used here. Check that your
use is allowed.
