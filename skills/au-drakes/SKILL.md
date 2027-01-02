---
name: au-drakes
description: "Find nearby Drakes supermarket locations in South Australia and Queensland by coordinates. Returns listed weekly trading hours, phone, address and distance in km, including non-retail locations. No dated holiday exceptions, stock or prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld,sa"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Drakes Supermarkets"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://drakes.com.au/stores/"
  thecolab.allowed_domains: "drakes.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Drakes locations and trading hours

Use Python 3.10+ and the repository's lib/nzfetch.py. No API key or login.
Pass a WGS84 latitude then longitude. The point goes to Drakes in a public
search URL, so prefer a town centre when precise coordinates are unnecessary.

```bash
python3 skills/au-drakes/scripts/cli.py near -34.9285 138.6007 --km 10 --json
python3 skills/au-drakes/scripts/cli.py near -27.4698 153.0251 --bbox 152.9,-27.5,153.2,-27.3 --format geojson
```

- Choose a radius of 10, 25 or 50 km (default 50). Use the source distance
  in km, not as a driving distance. Names include offices, warehouses and
  bottle shops. Check the name before identifying a supermarket. Return
  address fragments as listed, without inferring missing street names.
- One request returns up to 25 locations. At the cap, `partial` is true,
  `paging_complete` is false and `total` is unknown. No next page is offered.
  Otherwise `total` counts locations before the optional local box filter.
  `returned` counts output rows. No matches or invalid input exits 2.
- `--bbox minLon,minLat,maxLon,maxLat` keeps points inside or on the WGS84
  bounds after the radius search. It cannot recover results beyond the cap.
  GeoJSON uses longitude, latitude. Omit output flags for text.
- Give weekly hours in local 24-hour time, Australia/Adelaide (ACST/ACDT)
  or Australia/Brisbane (AEST year round). Null means unknown.
  Never infer current opening or holiday hours. Include the source URL
  and UTC retrieval time. No schedule date is provided (`data_date` null).

The [Drakes locator](https://drakes.com.au/stores/) lists no reuse licence
or commercial permission. See the [privacy policy](https://drakes.com.au/privacy/)
and [source notes](references/source-notes.md). Blocked requests, network
errors and changed responses exit 4, 5 and 6. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live query.
