---
name: nz-bnt-automotive
description: "Find BNT Automotive stores in New Zealand by name, address or map box. Read phone numbers, street addresses, locator coordinates and regular opening hours. No parts, prices, stock or live open status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "BNT Automotive"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://bntnz.co.nz/store-locator/json"
  thecolab.allowed_domains: "bntnz.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BNT Automotive stores

Run from this directory. This site refuses some cloud servers with HTTP
403. Run it from a New Zealand home connection. Allow at least 10 seconds
between requests per [robots.txt](https://bntnz.co.nz/robots.txt).

```sh
python3 scripts/cli.py --find Nelson --json
python3 scripts/cli.py --find Whangaparaoa
python3 scripts/cli.py --bbox 174.91,-36.92,174.94,-36.89 --format geojson
```

- With no filters, list all stores in the [locator](https://bntnz.co.nz/find-store).
  Search matches part of a name or address ignoring case and macrons.
  A match can be a street name. Check the full address. Searches also
  recognise Whanganui, both published spellings of Hawke’s Bay and
  four-digit postcodes where the locator omits a leading zero.
- Both filters apply locally. The box includes points on its boundaries.
  Supply west,south,east,north in WGS84 decimal degrees with increasing
  bounds. GeoJSON returns longitude then latitude.
- Cite the source URL and UTC retrieval time. The unpaged feed has no
  update date or independent store total. Counts refer to the feed only.
  Use the branch `url` where supplied. If `partial` is true, report the
  skipped stores and limit conclusions to the verified rows.
- Keep the full hours text including Saturday exceptions. Times are local
  (Pacific/Auckland). Missing days are unknown. No holiday or live status.
  Map pins and postcodes are as published, even three-digit postcodes.
- An empty box can return zero. Unmatched text or invalid input exits 2,
  blocked access 4, network failure 5 and changed data 6.

## Terms

BNT's [terms](https://bntnz.co.nz/terms-and-conditions) link to general
conditions of sale effective 1 May 2014. No licence for reuse of locator
data was identified. MIT covers the code.
See [source notes](references/source-notes.md) for field handling.

An empty locator FeatureCollection exits 0. An unmatched name in a populated locator still exits 2.
