---
name: nz-national-tracks
description: "Look up New Zealand's National Tracks pilot by track name or map box. Read source walking and cycling grades, dog, mobility, horse and off-road labels, track status and conditions by segment. No live access or route advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Herenga ā Nuku Aotearoa, Outdoor Access Commission"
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
  thecolab.source_url: "https://services2.arcgis.com/b5ADKIcWivL5vNaV/arcgis/rest/services/National_Tracks_Dataset_Pilot/FeatureServer/0"
  thecolab.allowed_domains: "services2.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# National Tracks Dataset pilot

Read the Outdoor Access Commission’s [pilot layer](https://www.arcgis.com/home/item.html?id=c67fa9a4ccae429faae8461bb5f5866e). Run from the skill folder.

```bash
python3 scripts/cli.py --name "Milford Foreshore" --json
python3 scripts/cli.py --name "Devon Dairies"
python3 scripts/cli.py --bbox 167.920,-44.68,167.93,-44.66 --format geojson
```

Supply a name, a box or both. Name matches a substring of Name or MainTrail ignoring case, macrons and quotes. Dashes count as spaces. Keep other accents, as in `Ragnarök`. Preserve the published spelling in answers. Use a single line of up to 90 characters with at least three letters or digits. Square brackets match literally. Wildcards are unsupported. Use WGS84 west,south,east,north. A box selects intersecting segments. GeoJSON returns full lines in longitude,latitude order.

If a name search exceeds 100 matching segments or 2,000 candidates, the CLI tries the literal spelling, ignoring case. Report the warning in `meta.warning` when only those matches are returned. This can preserve a narrow search such as `Tān`. Narrow the name or box on exit 2.

- Count mapped segments. Keep separate records for the same track. Read Walk, Bike, Horse, MobilityAccess, OffRoadVehicle, DogAccess and Status as source labels. Report ManagedBy separately from DataSupplier. Include Description alongside ConditionsOfUse, WebLink and DogWebLink. A description can qualify an Open label, for example by limiting use to events. Report any unmapped codes with the warning in `meta.warning`. Unmapped, unknown and null values cannot establish permission or prohibition.
- This monthly pilot combines national and local records and can omit tracks. An Open label cannot verify access now, legal rights, accessibility on the ground, hazard conditions or a continuous route. Report any conflicting labels separately. Use the DOC skill for DOC alerts.
- Report source URL, supplier, layer edit time (meta.latest_data), segment edit time if present and UTC retrieval time. These dates can reflect imports. They do not establish an inspection date. The data may be out of date.

Report any partial result with `meta.skipped_count` and `meta.skipped_ids`.
A completed fetch can still contain malformed records. If none of the
matching records can be verified, the CLI returns an error.

Credit Herenga ā Nuku Aotearoa, the Outdoor Access Commission, and the supplier named on each record. [Copyright and attribution](https://www.herengaanuku.govt.nz/copyright-and-attribution) gives CC BY 4.0 for Commission content unless excepted. The layer disclaims accuracy, completeness, fitness and third-party rights assurances. Check contributors’ rights before reuse. This lookup selects features, expands codes and optionally converts coordinates. See [source notes](references/source-notes.md).

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A verified map query with no records exits 0 on the first page. Map coverage remains unknown.
