---
name: au-health-regions
description: "Look up the Australian Primary Health Network (PHN), 2023 GP catchment or 2023 Modified Monash Model (MMM) rural classification at a public map point or within a map box. Returns intersecting codes and names from dated government layers. No address search, eligibility decision or provider advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Australian Government Department of Health, Disability and Ageing"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Modified_Monash_Model_2023/FeatureServer/0"
  thecolab.allowed_domains: "services5.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian health regions

Look up one published health geography at a public location.
The point or box is sent to ArcGIS. Use public coordinates only and omit
personal addresses, locations associated with a patient and health information.

Run from this skill directory. Coordinates are WGS84 decimal degrees, longitude
then latitude. Supply either a point or a box (west,south,east,north).

```bash
python3 scripts/cli.py mmm --point 130.8418 -12.4634
python3 scripts/cli.py phn --point 151.2153 -33.8568 --json
python3 scripts/cli.py gp --bbox 130.75,-12.5,131.1,-12.3 --format geojson
```

- `mmm` gives the [2023 Modified Monash Model](https://www.health.gov.au/topics/rural-health-workforce/classifications/mmm)
  class code and name for metropolitan, regional, rural or remote areas.
- `phn` gives the Primary Health Network code and name.
- `gp` gives the 2023 general practice catchment code and name.

ArcGIS tests intersection upstream. A box can touch multiple regions, even if its
centre is in just one. Keep every result, including point matches on a boundary.
Coordinate precision and datum transformations can affect boundary matches.
No match leaves classification unknown. These dated editions cannot confirm
program eligibility, service coverage or current boundaries.

JSON `meta` contains the layer URL, publication month, UTC retrieval time, query
geometry, match count, paging and skipped records. Report any partial results.
GeoJSON returns **one feature for the query point or box** with the matching
codes and names in `properties.matches`. Regional outlines are omitted.
Exit 2 means invalid input or no match, 4 blocked, 5 unavailable and 6
unverifiable data.

Adapted from the Australian Government Department of Health, Disability and
Ageing, based on Australian Bureau of Statistics data.
[MMM](https://www.arcgis.com/home/item.html?id=c582d51d0d604e9aba79c2b6786ef72d)
and [PHN](https://www.arcgis.com/home/item.html?id=4600e31efab349d289f967fa975db296)
use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[GP catchments](https://www.arcgis.com/home/item.html?id=771f5408ed44494fbc09d63a67ea89e7)
use [CC BY 2.5 Australia](https://creativecommons.org/licenses/by/2.5/au/).
Credit the sources and indicate changes. See `references/source-notes.md`.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
