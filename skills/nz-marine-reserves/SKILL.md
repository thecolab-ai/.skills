---
name: nz-marine-reserves
description: "Look up New Zealand marine reserves on the DOC map by name, longitude and latitude, or bounding box. Return boundaries, recorded hectares, NaPALIS IDs and legislation codes. Covers marine reserves only, excluding other fishing restrictions, rāhui and safety or permission decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Department of Conservation"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_Marine_Reserves_FHV/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ marine reserves

Use `scripts/cli.py` to look up polygons in the Department of Conservation (DOC) marine reserves layer. Keep extension records separate from the original reserve. Other marine protected areas, temporary closures, rāhui and fisheries rules fall outside this layer. Never infer permission or safety from a match or a missing match.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --name "Cape Rodney"
python3 scripts/cli.py --point 174.8 -36.26 --json
python3 scripts/cli.py --bbox 174.75,-36.30,174.85,-36.23 --format geojson
```

- With no filters, return the whole register. `--name` matches all supplied words in the published name locally, ignoring punctuation, case and macrons. Local nicknames may be absent.
- Use WGS84 decimal degrees, longitude first. DOC's server tests intersection with a point or a box (west,south,east,north), including boundaries. Split boxes at the antimeridian. Use `--bbox=-180,-90,180,90` syntax for a negative first coordinate. GeoJSON returns full polygons, including parts outside the box.
- Quote the matched names, NaPALIS IDs, layer edit time (`latest_data`), retrieval time and warning. Dates on records are DOC start and end fields in New Zealand local time. UTC timestamps end in Z. A null end date is unspecified. A null recorded area means unknown hectares. Never sum extension and original areas into an inferred reserve size.
- `complete` means every page matched the requested count. `total` counts returned records. Missing matches return an explicit error. The map can be out of date and cannot establish legal boundaries.

[DOC's terms](https://www.arcgis.com/home/item.html?id=8c8b619c000f449dadb69d2103424bd1) allow commercial use under CC BY 4.0. Keep the written Crown attribution in `meta.attribution`, state when the data was acquired, identify any changes and say it may now be out of date. DOC gives no accuracy or completeness warranty.

See [source notes](references/source-notes.md) for field and freshness checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live point.
