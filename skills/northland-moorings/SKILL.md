---
name: northland-moorings
description: "Look up a mooring number or mapped moorings in a Northland, New Zealand bounding box. Return the IRIS reference, council point coordinates, mooring type and the maximum vessel length field with unconfirmed units. No vacancy, navigation or permission checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "transport"
  thecolab.source_owner: "Northland Regional Council"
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
  thecolab.source_url: "https://services2.arcgis.com/J8errK5dyxu7Xjf7/ArcGIS/rest/services/IRIS_Moorings__Public/FeatureServer/0"
  thecolab.allowed_domains: "services2.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Moorings

Read [Northland Regional Council’s public mooring layer](https://www.arcgis.com/home/item.html?id=186d23ac3fa0453a9722411bb0fbe4bc)
by number, map box or both. Run from this skill directory.

```sh
python3 scripts/cli.py M1521 --json
python3 scripts/cli.py c1522
python3 scripts/cli.py --bbox 173.5288,-34.9863,173.5293,-34.9858 --format geojson
```

Numbers match the complete identifier. Quotes, case and a space or dash
between the prefix and digits are ignored. For example, `M–1521` matches `M1521`.
Keep punctuation after the digits. `A10-2` and `A10 2` are distinct.
Use WGS84 decimal degrees in west,south,east,north order. The CLI
checks points against the exact box locally, including boundaries. Narrow
the search if it would fetch over 500 candidate records.

JSON returns `results`. GeoJSON returns a FeatureCollection. Both include
`meta` with the layer URL, UTC retrieval time, last data edit for the whole
layer, licence, warnings, candidate count, matched total and paging flag.
Layer edits over 90 days old are flagged. Individual record dates and
coverage are unknown.

Report the mooring number, IRIS `reference`, type, coordinates and raw
`max_vessel_length_permitted`. **No length unit is given** in the layer.
Keep nulls and zero values explicit. The map does not show availability,
permission, actual vessel size or safe positions for navigation. Missing
records cannot establish that an area has no moorings.

Report any partial result with `meta.skipped_count` and `meta.skipped_ids`.
A completed fetch can still contain malformed records. If none of the
matching records can be verified, the CLI returns an error.

## Terms

Credit Northland Regional Council. The [item terms](https://www.arcgis.com/home/item.html?id=186d23ac3fa0453a9722411bb0fbe4bc)
link to [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) but also
specify non-commercial use. Use only for non-commercial purposes unless
the council clarifies. The council disclaims accuracy, completeness,
availability and currency. Output selects fields, trims labels and uses
ArcGIS’s WGS84 transformation. See [source notes](references/source-notes.md).

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A verified empty candidate list exits 0. Coverage remains unknown.

A null ID list requires a separate count of zero for the same query. Inconsistent counts exit 6.
