---
name: nsw-rest-areas
description: "Find NSW, Australia roadside rest areas by road, suburb, local government area, vehicle type, map area or facilities. Returns directory status, access direction and toilet counts. No live closures, occupancy or navigation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/nsw-rest-areas"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW rest areas

Use the directory from this skill folder. **Include each site's published
status and record date.** Results can include closed areas or sites with
no status. Current access, vacancies and temporary closures are unknown.
This directory excludes TfNSW inspection bays.

```bash
python3 scripts/cli.py --road "Hume Highway" --vehicle heavy --facility disabled_toilet --limit 2
python3 scripts/cli.py --lga "Greater Hume" --road "Hume Hwy" --json
python3 scripts/cli.py --name Woolabrar --json
python3 scripts/cli.py --suburb Holbrook --bbox 147.30,-35.74,147.32,-35.72 --format geojson
```

- Combine partial road, suburb, local government area (`--lga`) and site
  name filters. Road searches include both Hwy and Highway. Preserve the
  directory's road name, LGA, region and responsible authority.
  Vehicle is light or heavy. Both include sites marked for both classes.
  Keep vehicle labels, side of road and both access direction fields.
  Never infer a route from them.
- Repeat `--facility` to require all selected facilities. Use `toilets`
  for positive counts, or a published flag such as `disabled_toilet`,
  `picnic_table`, `shelter`, `playground`, `bbq`, `fuel_available`,
  `food_available`, `litter_bins` or `driver_reviver`. Missing flags
  and counts are unknown. Flags cannot establish availability or hours.
- The inclusive west,south,east,north box filters approximate WGS84 points
  locally. GeoJSON uses longitude,latitude in degrees. Directory precision
  only. Results sort by name. Limit defaults to 10 (1–1000). Report matched
  and returned counts. Paging covers the whole CSV before local truncation.
  If `partial`, give the count and names in `skipped`. A miss in an
  incomplete directory exits 6.
- `latest_data` is the maximum row update date. Use each record's
  `last_updated` calendar date, file modification date and UTC retrieval
  timestamp. Source calendar dates carry no time zone.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/nsw-rest-areas).
Under the [data licence](https://opendata.transport.nsw.gov.au/datalicence)
(CC BY 4.0), attribute the source and identify changes. Data is filtered
and formatted. No endorsement. The [acceptable use policy](https://opendata.transport.nsw.gov.au/sites/default/files/2024-09/TfNSW-Acceptable-Use-Policy.pdf)
prohibits excessive or disruptive use. See [source notes](references/source-notes.md).
