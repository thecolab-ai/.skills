---
name: act-public-trees
description: "Look up public street and park trees in Canberra and the Australian Capital Territory by suburb, location, map area, asset ID or genus. Read botanical names, native or exotic labels and record dates. Does not verify current condition, legal protection or private trees."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Australian Capital Territory"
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
  thecolab.source_url: "https://services1.arcgis.com/E5n4f1VY84i0xSjy/ArcGIS/rest/services/ACTGOV_Tree_Assets/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.actmapi.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public trees

Run from the skill folder with Python 3.10+ and internet access.
These are tree assets owned or managed by
the ACT City and Environment Directorate. Private trees and trees managed
by other agencies can be absent.

```bash
python3 scripts/cli.py --suburb Kaleen --location Shannon --genus Eucalyptus --limit 2
python3 scripts/cli.py --asset TREE1206 --json
python3 scripts/cli.py --bbox 149.134,-35.177,149.136,-35.176 --limit 2 --format geojson
```

- Give at least one filter. Combine exact suburb, genus and asset ID,
  a location substring (street or park name) and a map area in WGS84
  decimal degrees, west,south,east,north. Case and macrons are optional.
  Use O’Connor or OConnor. Location searches include spelling variants
  such as O’Keefe and Okeefe, and Tenison–Woods and Tenison Woods.
  The ACT ArcGIS service receives these filters before paging.
- Report the recorded botanical name, origin label, location and asset
  edit date together. Blank locations, operational states, names and
  classifications are unknown (JSON null).
  Address, asset ownership, maintenance, registration and heritage labels
  describe the inventory record. ACTIVE is a register entry. Presence today, condition, ownership of a
  property and legal protections cannot be inferred. Pins are approximate.
- Times are UTC. Canberra observes Australia/Sydney time including daylight
  saving. The layer edit date can be newer than the individual records.
- Report the total and current page size. Use `--limit` (1–100, default
  20) and set `--offset` to `meta.next_offset` until null. Pages are
  ordered by object ID. Restart if the layer changes between pages.
  Report skipped IDs and `meta.skip_reasons`. Skips use the object ID
  when the asset ID is missing or unreadable. A missing object ID uses
  the row position and any readable asset ID. A damaged record can
  leave results partial even when this is the last page.
- With a map box, totals and offsets count ArcGIS candidates. The service
  can include nearby points outside the box. Report excluded IDs from
  `meta.skipped` and count only returned points as inside. Continue at
  `next_offset` even if an entire page is excluded (exit 2).

[ACTGOV Tree Assets](https://www.arcgis.com/home/item.html?id=d401a7266ba74dc18c1902ae6e71fe90)
from ACTmapi © Australian Capital Territory. Filtered and reformatted.
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The additional
[ACTmapi terms and disclaimer](https://www.actmapi.act.gov.au/terms-and-conditions)
apply on access. Information is supplied without warranty and use is at
your own risk. Retain creator credit, source link, modification history
and notice of these terms and disclaimer when sharing.

See `references/source-notes.md` for completeness and dates. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

ACTmapi’s robots.txt asks for 20 seconds between requests and excludes GPTBot on its website, while the separate ArcGIS service used here returned 403 for robots.txt.
