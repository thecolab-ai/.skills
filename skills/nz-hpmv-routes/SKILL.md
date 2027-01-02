---
name: nz-hpmv-routes
description: "Look up which sections of a New Zealand road or state highway are on NZTA's published full HPMV (High Productivity Motor Vehicle, heavy truck) network. Answers \"is Avalon Drive on the HPMV network\", \"which roads in Selwyn are HPMV approved\", \"HPMV sections of SH5\", with the section limits, comments and council. Not for route planning, permits, 50MAX, bridge weight limits or road closures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ Transport Agency Waka Kotahi"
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
  thecolab.source_url: "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/Freight_HighProductivityMotorVehicleRoutes_MOUAgreed/FeatureServer"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ HPMV Routes

Sections listed by NZ Transport Agency Waka Kotahi as approved to carry full
High Productivity Motor Vehicles under permit, from its
[public map layer](https://www.arcgis.com/home/item.html?id=1565d36e5a3e415c983883a070667a9c).

```bash
python3 scripts/cli.py road "Avalon Drive" --council Hamilton
python3 scripts/cli.py road --council Selwyn --limit 20 --json
python3 scripts/cli.py highway 5 --json
python3 scripts/cli.py highway --name "Waikato Expressway"
python3 scripts/cli.py highway --near -37.765,175.25 --radius-m 3000
python3 scripts/cli.py road --bbox 175.22,-37.79,175.27,-37.74 --format geojson
```

- `road` covers council roads. Names match whole words in any case, and `Rd`
  matches `Road`. The same name can exist in several councils, so check
  `road_controlling_authority`.
- `highway` covers state highways. `1` means 1N and 1S. Sections are published as
  location codes such as `005-0240-R4` (highway, reference station, ramp), so use
  `map_box` to place them. A few have names instead: use `--name`.
- `--near LAT,LON` and `--bbox west,south,east,north` find sections that touch the
  area. Coordinates are WGS84 degrees and distances metres.

## Reading the answer

- Always pass on `comments`. Some sections are limited, for example to dangerous
  goods vehicles, or say which bridge not to cross.
- `extent` is the published start and end. "Full length" is the source's wording.
- `mou_status` is the source's own label. Report it if it is not `MOU Agreed`.
- An empty answer means the layer lists nothing. It does not prove that a road is
  closed to HPMVs, and a listing is not a permit.
- If `meta.partial` is true, say so. `meta.notes` gives the reason and next page.
- State when the data was retrieved and that it may now be out of date. NZTA asks
  for both. `meta.latest_data` is the layer's last edit. NZTA publishes monthly.

For posted bridge limits use `nz-bridge-restrictions`. Terms, fields and failure
codes are in [source notes](references/source-notes.md). `scripts/arcgis.py` does
the fetching and checking.
