---
name: northland-resource-consents
description: "Read Northland Regional Council resource consent application map records by IRIS reference or bounding box in New Zealand. Get IRIS references, activities, recorded status and map geometry. Dated snapshot only, no current permit or property determinations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "government"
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
  thecolab.source_url: "https://services2.arcgis.com/J8errK5dyxu7Xjf7/arcgis/rest/services/Resource_Consents_/FeatureServer"
  thecolab.allowed_domains: "services2.arcgis.com,www.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland resource consents

Read [Northland Regional Council’s application map](https://www.arcgis.com/home/item.html?id=51ce8cc70b454bd6bf3c6a1c1197842e)
from this folder. The box examples cover parts of Whangārei.

```bash
python3 scripts/cli.py --reference AUT.033848.01.01 --json
python3 scripts/cli.py --bbox 174.319,-35.73,174.326,-35.724 --json
python3 scripts/cli.py --bbox 174.319,-35.729,174.3192,-35.7288 --format geojson
```

Supply the full IRIS reference (case insensitive), a box or both.
Dashes or spaces between the groups in `AUT.033848.01.01` also work.
Keep any source prefix such as `IN ERROR` when searching and reporting
a marked reference. Never treat it as the unmarked reference.
Use WGS84 decimal degrees in west,south,east,north order, at most 0.1
degrees per side. ArcGIS selects intersecting point, line and polygon
features upstream. Shapes can extend outside the box. Narrow the box if
more than 200 features match. A failed layer is
an error. A missing record cannot establish an absence of consents.

- Return the IRIS reference, activity, subtype and **recorded** status.
  Preserve nulls as unknown. Do not infer a permit's validity, an individual
  application's date, legal rights, boundaries or effects on a property.
- Include the layer URL, UTC retrieval time, layer edit times and warning.
  NRC describes nightly updates. On verification all three edit times were
  over a month old. Always treat this as a snapshot. Edits older than two
  days trigger a warning. `latest_data` is the latest edit across layers.
- `total` counts mapped features. One reference can have several features.
  Report `distinct_known_references` separately. `paging_complete` confirms
  all batches were read. Points include WGS84 `longitude` and `latitude`.
  GeoJSON adds the full geometries. Skipped IDs include the layer name.

Report any partial result with `meta.skipped_count` and `meta.skipped_ids`.
A completed fetch can still contain malformed records. If none of the
matching records can be verified, the CLI returns an error.

## Terms

Credit Northland Regional Council. The [catalogue terms](https://www.arcgis.com/home/item.html?id=51ce8cc70b454bd6bf3c6a1c1197842e)
name CC BY 4.0 and explicitly specify non-commercial use. Restrict use
to non-commercial purposes unless NRC clarifies. NRC disclaims accuracy,
completeness, availability and currency and sets indemnity and liability
conditions. Output selects fields and uses ArcGIS's WGS84 transformation.
See [source notes](references/source-notes.md).

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A verified map query with no records exits 0 on the first page. Map coverage remains unknown.
