---
name: nsw-hunter-water-outages
description: "Find Hunter Water outages in Newcastle and the Lower Hunter, NSW, Australia by suburb, street, request ID or map category. Returns reported issues, planned and current interruptions and completed works. No address-level supply check or restoration guarantee."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Hunter Water Corporation"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services7.arcgis.com/9nlQUywsHzFwAwIM/arcgis/rest/services/Outage_Map_Primary_View/FeatureServer/0"
  thecolab.allowed_domains: "services7.arcgis.com,www.hunterwater.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hunter Water outages

Read the classified points on the [current water outages map](https://www.hunterwater.com.au/water-and-environment/your-water-supply/current-water-outages) for Newcastle and the Lower Hunter in NSW.

```bash
python3 skills/nsw-hunter-water-outages/scripts/cli.py --json
python3 skills/nsw-hunter-water-outages/scripts/cli.py --category planned
python3 skills/nsw-hunter-water-outages/scripts/cli.py --suburb Cessnock --street "Mount View Road"
```

With no filter, results include completed works. Combine `--suburb` (impacted suburbs), `--street` (impacted or proposed streets), `--request` (exact request ID) and `--category` as needed. Suburb and street fragments ignore case, accents, quotes and dash styles. Street searches recognise common endings like Road and Rd. Keep proposed streets distinct from impacted ones.

| Category | Published code | Map meaning |
| --- | --- | --- |
| reported | RAISED | Water supply issue reported |
| planned | PLANNED | Planned works may interrupt supply |
| current | WATER_OFF | Current outage |
| completed | WATER_ON | Recently completed works |

Give the request ID, category, listed suburbs and streets, available planned or actual times, map link and layer edit time. Dates include Australia/Sydney offsets. Any estimated shutdown duration is in hours. Never turn a duration into a promised restoration time. Null means unknown. Report elapsed-start warnings and the number of points missing suburb information. A missing match, a report or a completed listing cannot establish supply to an address.

JSON `results` contains matching points. `meta` gives the source URL, layer edit time (`latest_data`), UTC retrieval time, total classified points, matched count and paging completeness. Use `meta.map_url` for the public map. Distinct `objectid` points can share a request ID. Quote `no_impacted_parcels` per point only. It counts parcels, which may overlap across points. If `meta.partial` is true, report the skipped IDs and count in `meta.warning`. Excludes unclassified records, individual parcel details and area polygons. No customer counts, health guidance or historical coverage. Requires Python 3.10+ and Australia/Sydney zone data.

Credit **© Hunter Water Corporation**. Its [copyright notice](https://www.hunterwater.com.au/copyright-and-disclaimer) permits reuse with credit and requires written permission for changes, advertising, charges above cost or inclusion in a product for sale. Third-party material is excluded. No separate licence appears on the map layer. Check authorisation before reuse. See [source notes](references/source-notes.md).
