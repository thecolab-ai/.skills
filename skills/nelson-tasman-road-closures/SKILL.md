---
name: nelson-tasman-road-closures
description: "Find New Zealand local road closures, detours and restrictions by road name or map area in Nelson and Tasman. Read the councils’ shared RAMM map, including planned works and restricted access. Excludes state highway incidents, route planning and passability decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson,tasman"
  thecolab.category: "transport"
  thecolab.source_owner: "Tasman District Council and Nelson City Council"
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
  thecolab.source_url: "https://services1.arcgis.com/ysqWABlYAPsirBVh/arcgis/rest/services/RAMMWFS_LocalRoadClosures_NCCTDC_public_view/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,tdc.maps.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson and Tasman local road notices

Read the **Local Road Closures (NCC and TDC)** layer on the councils'
[shared map](https://tdc.maps.arcgis.com/apps/instant/basic/index.html?appid=727c983d6f3148cbbd79118345032180).
Use `nz-road-closures` for NZTA state highways.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --road "Wairoa Gorge"
python3 scripts/cli.py --bbox 173.27,-41.29,173.29,-41.26 --format geojson
```

- Start with all notices. For a particular section, `--road` requires all the
  supplied words in the location, ignoring case, punctuation and macrons.
  Examples depend on changing listings. Multiple segments may have different restrictions.
- The server intersects the road lines with a WGS84 box in west,south,east,north
  order in decimal degrees. GeoJSON returns full lines (longitude, latitude).
- Quote the location, map date, restriction, description and notes together.
  Notes may qualify earlier wording. The date alone gives no start or end time.
  The list includes past and future dates. Never infer current passability.
- Report `feed_updated_utc` and `meta.retrieved_at` separately. The refresh time
  does not establish when someone checked the road. See [source notes](references/source-notes.md).

Credit Tasman District Council, Nelson City Council and RAMM.
The [ArcGIS item](https://www.arcgis.com/home/item.html?id=9d6194c475264fb2a15926ecc8e3d8ca)
states no reuse licence or terms. Commercial reuse rights are unknown.
