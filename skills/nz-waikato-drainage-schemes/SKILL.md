---
name: nz-waikato-drainage-schemes
description: "Find the Waikato Regional Council land drainage scheme, rating class and council drains at a paddock or in a drainage district. Answers \"is my farm near Huntly in a drainage scheme\", \"what drainage rating class is this land\", \"which council drains are close to here and how long are they\", \"drains in the Hautapu drainage district\". Waikato Regional Council land drainage only. Not for dollar rates, rates bills, flood or river schemes, stormwater, private drains, maintenance dates or other regions."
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
  thecolab.source_url: "https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_RACS_LDS_SCHEME/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Waikato Drainage Schemes

Rural land drainage areas, rating classes and drains recorded by Waikato Regional
Council.

```bash
python3 scripts/cli.py --at -37.5174,175.0975
python3 scripts/cli.py --at -37.5174,175.0975 --radius-m 500 --json
python3 scripts/cli.py --district Hautapu --limit 200 --json
python3 scripts/cli.py --list
```

`--at LAT,LON` gives the scheme and rating class mapped at a WGS84 point, and the
drains within `--radius-m` metres (default 200). Find the coordinates of an address
with another skill, such as `nz-place`. `--district` gives one drainage district and
its drains. An unknown or ambiguous district is an error that lists the names.

| `source` in the record | Main fields |
|---|---|
| `scheme` | `district`, `scheme`, `area_ha` |
| `rating-class` | `rating_class`, `rate_type`, `rating_district`, `rating_note` |
| `drain` | `asset_id`, `drain_number`, `asset_state`, `length_m`, `map_box` |

## Reading the answer

- `rating_class` is the published letter and `rate_type` the published rate code. The
  source does not say what each letter means or costs. Do not turn it into dollars.
- Always pass on `rating_note`, for example "not rated" or a limit to one district.
- The rating map names its districts separately: a point can be in scheme district
  "Pukekapia 1" and rating district "Pukekapia No2". Give both as published.
- `drain_number` is only unique within a district. Use `asset_id` to name a drain.
- `asset_state` is `Existing` or `Disposed`. `remark` marks the few drains that the
  council says it does not currently administer.
- `length_m` is the recorded length of the whole drain, in metres, not the part nearby.
- An empty answer means that the council maps nothing there. Private drains and
  district council drains are not included.
- If `meta.partial` is true, or a source has `failed`, say what is missing.

`meta.latest_data` is the latest refresh of the layers that supplied results, or of all readable layers for an empty answer.
The drain lines themselves can be many years old. Credit Waikato Regional Council (CC BY
4.0). Terms, traps and failure codes are in [source notes](references/source-notes.md).
`scripts/arcgis.py` does the fetching and checking.
