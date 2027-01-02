---
name: far-north-facilities
description: "Locate council-mapped public boat ramps, wharves and jetties, toilets, parks, playgrounds, drinking fountains, BBQs and RV dump sites in New Zealand’s Far North District by name or map area. Excludes opening hours, closures, accessibility and navigation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "far-north"
  thecolab.category: "government"
  thecolab.source_owner: "Far North District Council"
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
  thecolab.source_url: "https://services5.arcgis.com/H4FlrMy6xTBd6Ywx/arcgis/rest/services/DistrictFacilities_FNDC_public/FeatureServer/0"
  thecolab.allowed_domains: "services5.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Far North Facilities

Use the public District Facilities layer for places in the Far North District
of Northland. Report each label, ward and map point as published.

```bash
python3 scripts/cli.py --kind ramp Mangonui --json
python3 scripts/cli.py --kind fountain "water tap"
python3 scripts/cli.py --bbox 173.526,-34.988,173.529,-34.986 --format geojson
```

Omit `--kind` for all eight categories. Choices are `ramp`, `jetty` (the council's
whole Wharf or Jetty category, including some boat grids), `toilet`, `park`,
`playground`, `dump` (RV dump site), `fountain` and `bbq`. Optional search text
matches part of a name or location note, or a full ward name such as
`Kaikohe-Hokianga`. Matching ignores case, macrons, apostrophes and dash style.
Quote `asset_sub_type` alongside the label when useful. A boat grid can
have the subtype Wharf. Labels may
omit the town or be missing entirely. To find all mapped points inside an area,
omit the text and use `--bbox west,south,east,north` in WGS84 decimal degrees.
Edges count. Coordinates are longitude then latitude.

Give the [council map source](https://www.arcgis.com/home/item.html?id=45435b258c0f43cf8f8eb83385595e9f)
and retrieval time with answers. The UTC `latest_data` dates the whole layer.
Individual update dates are unknown. Mention warnings, including a layer edit
over 90 days old. `listed` counts public records in the selected categories before
text and map filtering. `total` counts readable matches. If `partial` is true,
report `skipped_count` and the affected records in `skipped`.

A point is a mapped asset. Even an `asset_status` of "In service" gives no
assurance of public access, opening today, drinking water quality, tide or
launch safety. A missing match gives no evidence that a facility is absent.
No bookings, directions or navigation.

The [layer terms](https://www.arcgis.com/home/item.html?id=45435b258c0f43cf8f8eb83385595e9f)
state [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
Credit Far North District Council and identify changes such as filtering and
coordinate conversion. The service host refused the robots.txt request, so its
directives could not be verified. See `references/source-notes.md`.
