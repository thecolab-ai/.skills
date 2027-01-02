---
name: nz-waitomo-fuel
description: "Find New Zealand Waitomo fuel stops by location and listed services such as high-flow diesel, GoClear, premium 95, car wash, hydrogen and EV charging. Includes opening-soon flags and map points. No prices, live fuel stock, hours or operating status."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Waitomo Group Limited"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://waitomogroup.co.nz/fuel-stop-finder"
  thecolab.allowed_domains: "waitomogroup.co.nz,www.waitomogroup.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waitomo fuel and facilities

Query the [Waitomo Fuel Stop Finder](https://waitomogroup.co.nz/fuel-stop-finder)
with Python 3.10+ and the standard library.

```bash
python3 scripts/cli.py --query "Rosebank Road"
python3 scripts/cli.py --service carwash --service ev --json
python3 scripts/cli.py --bbox 175.32,-37.80,175.35,-37.77 --format geojson
```

Choose at least one filter. Repeat `--service` to require all listed features.
Choices are `91`, `95`, `diesel`, `high-flow`, `goclear`, `ev`, `carwash`
and `hydrogen`. The query matches part of a name, address, suburb, town or
region ignoring case and macrons. Filters with no matching listing exit 2.
Map boxes use west,south,east,north in WGS84 degrees.

- Give the site name, address, `listed_services` and `site_labels`. Always
  flag `opening_soon` listings. A Diesel Stop may also list petrol.
- Include the source URL and UTC retrieval time. Waitomo gives no update
  date. No operating status, opening hours, current outages, price or stock.
  A missing feature or map area means no matching listing, not no service.
- Use addresses to disambiguate. Region labels vary and can name suburbs.
  Public map points are approximate.

Waitomo Group Limited retains copyright. Its [general terms](https://waitomogroup.co.nz/terms)
cover customer accounts and purchases. No open licence was identified.
Check permission before republishing. See [source notes](references/source-notes.md).
