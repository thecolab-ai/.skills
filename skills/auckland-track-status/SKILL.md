---
name: auckland-track-status
description: "Look up Auckland Council park track closures in New Zealand by track, park or map box. Compare each segment’s access code with the Auckland Track Status map legend, including pending closures, repairs and kauri dieback closures hidden by the map. No live access or safety verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Auckland Council"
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
  thecolab.source_url: "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/TrackTrailCycleway/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland park track status

Use [Auckland Council's track layer](https://www.arcgis.com/home/item.html?id=bfc82f2e2b7b448bb904096a5b51d491) together with its [public map](https://www.arcgis.com/home/item.html?id=4387e9e6a93f434ab4e9ac3845aabf4f). A track may have several sections with different access labels. The map can omit closed sections or group tracks pending closure with other open tracks.

```bash
python3 scripts/cli.py --name "Piha Valley"
python3 scripts/cli.py --park "Eskdale Reserve" --json
python3 scripts/cli.py --name "Clark Bush" --bbox 174.64,-36.95,174.65,-36.94 --format geojson
```

Search by part of a name or park (three or more letters or digits, case insensitive, macrons optional). Filters combine. The search includes spelling variants such as Eve’s and Eves or Zig–Zag and Zig Zag. The WGS84 box uses west,south,east,north in degrees and returns whole intersecting segments. GeoJSON returns lines with longitude first. Narrow a search that exceeds 100 segments.

- Report each distinct `access` label and count segments. Preserve differences between track sections. Treat missing names, dates, status or legend as unknown. A named search can miss unnamed segments, so use a park or map box to include them.
- Give the underlying `status_code` and `access` even when the map `legend` is less specific. `excluded_by_map_filter` reflects only the map's status filter. No search can establish that a route is currently open, permitted or safe.
- Report `kauridieback_track` and `kauridieback_mitigated` as recorded flags (1 yes, 0 no, null unknown). They cannot establish current access.
- When `skipped_count` is positive, give the missing IDs and reasons from `skip_reasons`. Counts by status then cover only the returned segments.
- Include both sources and the UTC layer and retrieval times. A segment edit or layer refresh can reflect a bulk copy. The date of the last field check is unknown. Use `doc-nz` for DOC alerts.

© Auckland Council. The [layer disclaimer](https://www.arcgis.com/home/item.html?id=bfc82f2e2b7b448bb904096a5b51d491) calls this data illustrative and requires independent on-site verification before action. It disclaims accuracy and completeness, and credits LINZ for land parcel boundaries. No open licence was identified. Check permission for reuse. See [source notes](references/source-notes.md).

The ArcGIS host refused robots.txt with HTTP 403, so its crawler rules are unknown.
