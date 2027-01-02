---
name: nz-waikato-peat-lakes
description: "Find which Waikato lake catchments cover a place, and whether the Waipā District Plan maps its soil as peat, other or high class. Answers \"is this farm in the Lake Ngāroto catchment\", \"is my land near Te Awamutu mapped as peat soil\", \"which Waikato lakes are peat lakes and how big are their catchments\". Lake units cover the Waikato and Waipā river catchments. Soil and overlay cover Waipā District only. Not for water quality, swimming, lake surface area, consent rules or land outside Waikato."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Waikato Regional Council"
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
  thecolab.source_url: "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_HEALTHY_RIV_FMU_LAKE/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com,services9.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Waikato Peat Lakes

Lake management unit catchments from Waikato Regional Council, with the peat lake
overlay and soil classes of the Waipā District Plan.

```bash
python3 scripts/cli.py --at -37.94,175.303
python3 scripts/cli.py --at -37.94,175.303 --json
python3 scripts/cli.py --lake "Lake Ngaroto"
python3 scripts/cli.py --type Peat --json
```

`--at LAT,LON` asks all three maps about one WGS84 point. Find the coordinates of an
address with another skill, such as `nz-place`. `--lake` matches the start of words,
with or without macrons. `--type` is Peat, Riverine, Volcanic or Dune.

| `source` in the record | Covers | Says |
|---|---|---|
| `regional-lake-catchment` | 57 lakes in the Waikato and Waipā river catchments | Lake, type, rank, catchment area |
| `waipa-peat-lake-catchment` | Waipā District | The point is in a district plan peat lake catchment area |
| `waipa-soil-class` | Waipā District | `Peat Soil`, `Other Soil` or `High Class Soil` |

## Reading the answer

- **Being in a peat lake's catchment does not make the soil peat.** Give both facts.
- One point can lie in several lake catchments. The council's `order_rank` says which
  comes first: 1 has primacy over 2 and 3. Report all of them.
- `Peat Soil` areas are drawn on top of `Other Soil`, so a peat point returns both.
  Report it as peat. `Other Soil` alone means that the plan does not map peat there.
- `catchment_ha` is the land area that drains to the lake, in hectares, not the size
  of the lake. The regional and district areas for one lake can differ.
- `meta.in_waipa_district_soil_map` false means that the soil is not mapped here. Say
  "unknown", not "not peat". Null means that the soil source failed.
- No lake unit at a point means only that it is in none of the 57 mapped catchments.
- If `meta.partial` is true, name the source in `meta.sources` that failed.
- These maps are not a soil test or a property's planning rules.

The lake units were last edited in May 2023 and the district layers in June 2026.
`meta.sources` gives each current date. Credit both councils (CC BY 4.0). For water
quality use `lawa-nz`. Terms, traps and failure codes are in
[source notes](references/source-notes.md). `scripts/arcgis.py` does the fetching.
